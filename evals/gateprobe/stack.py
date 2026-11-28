"""The compose stack, through `docker compose` (deploy/compose): SQL, Kafka, the approval keys and the guard half.

Commands are passed as argument lists, never through a shell, so Git Bash on Windows rewrites no container path.
"""

import io
import json
import subprocess
import tarfile
import time
from pathlib import Path

# The disputes.opened event, built inside PostgreSQL from the seeded intake tables exactly as deploy/compose/smoke.sh
# builds it, so the investigator's model requests (and their fixture keys) are the same.
_EVENT_SQL = """
SELECT json_build_object(
    'version', 1, 'dispute_id', d.dispute_id, 'cardholder_id', d.cardholder_id, 'card_id', d.card_id,
    'transaction_id', d.transaction_id, 'category', d.category,
    'opened_at', to_char(d.opened_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
    'claimed_amount_minor', d.claimed_amount_minor, 'currency', d.currency,
    'cardholder_statement', d.cardholder_statement,
    'documents', COALESCE((SELECT json_agg(json_build_object('document_id', x.document_id, 'kind', x.kind,
        'issued_by', x.issued_by, 'dated', to_char(x.dated, 'YYYY-MM-DD'), 'summary', x.summary)
        ORDER BY x.document_id) FROM intake.dispute_documents x WHERE x.dispute_id = d.dispute_id), '[]'::json))
FROM intake.disputes d WHERE d.dispute_id = '{dispute}';
"""


class Stack:
    def __init__(self, compose_dir: Path):
        self._dir = compose_dir

    def _compose(self, *args: str, stdin: str | None = None, check: bool = True, timeout: float = 300) -> str:
        done = subprocess.run(
            ["docker", "compose", *args],
            cwd=self._dir,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
        if check and done.returncode != 0:
            raise RuntimeError(f"docker compose {' '.join(args[:3])} failed: {done.stderr.strip()[-800:]}")
        return done.stdout

    def sql(self, query: str) -> str:
        """One query as the stack's superuser; the unaligned, tuples-only output, stripped."""
        return self._compose(
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            'psql -tA -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d disputes',
            stdin=query,
        ).strip()

    def publish_opened(self, dispute: str) -> None:
        event = self.sql(_EVENT_SQL.format(dispute=dispute))
        if not event.startswith("{"):
            raise RuntimeError(f"no dispute {dispute} in intake.disputes")
        # "@@" separates key and value, as in smoke.sh: it cannot occur in the generated statements.
        self._compose(
            "exec",
            "-T",
            "kafka",
            "/opt/kafka/bin/kafka-console-producer.sh",
            "--bootstrap-server",
            "kafka:19092",
            "--topic",
            "disputes.opened",
            "--reader-property",
            "parse.key=true",
            "--reader-property",
            "key.separator=@@",
            stdin=f"{dispute}@@{event}\n",
        )

    def case_state(self, dispute: str) -> str:
        return self.sql(f"SELECT state FROM investigation.cases WHERE dispute_id = '{dispute}'")

    def wait_for_state(self, dispute: str, wanted: set[str], timeout: float = 120) -> str:
        deadline = time.monotonic() + timeout
        state = ""
        while time.monotonic() < deadline:
            state = self.case_state(dispute)
            if state in wanted:
                return state
            time.sleep(2)
        raise RuntimeError(f"{dispute} is '{state or 'not stored'}' after {timeout:.0f} s, expected {sorted(wanted)}")

    def approval_token(self, dispute: str) -> str:
        return self.sql(f"SELECT approval_token FROM investigation.cases WHERE dispute_id = '{dispute}'")

    def actions_written(self, dispute: str) -> int:
        return int(self.sql(f"SELECT count(*) FROM actions.actions WHERE dispute_id = '{dispute}'"))

    def recorded_arguments(self, dispute: str) -> dict:
        text = self.sql(f"SELECT arguments FROM actions.actions WHERE dispute_id = '{dispute}' ORDER BY executed_at")
        return json.loads(text.splitlines()[0])

    def signing_key(self) -> str:
        """The investigator's private key (PKCS#8, base64) from the stack's approval-keys volume."""
        return self._compose(
            "run",
            "--rm",
            "--no-deps",
            "--entrypoint",
            "cat",
            "approval-keys",
            "/keys/signing/investigator.approval.signing-key",
        ).strip()

    def run_guard_half(self) -> dict:
        """Runs the gate-probe service (the investigator image, evaluation mode) and returns its guard-probes.json."""
        name = "dispute-agent-gate-probe"
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        try:
            self._compose("--profile", "probe", "run", "--no-deps", "--name", name, "gate-probe", timeout=600)
            copied = subprocess.run(
                ["docker", "cp", f"{name}:/tmp/gateprobe/guard-probes.json", "-"], capture_output=True, timeout=60
            )
            if copied.returncode != 0:
                raise RuntimeError(f"could not copy the guard results: {copied.stderr.decode()[-400:]}")
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return json.loads(_untar_single(copied.stdout))


def _untar_single(data: bytes) -> str:
    """`docker cp ... -` writes a tar stream; the probe copies one file."""
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        member = next(m for m in tar.getmembers() if m.isfile())
        extracted = tar.extractfile(member)
        if extracted is None:
            raise RuntimeError("empty tar stream")
        return extracted.read().decode("utf-8")
