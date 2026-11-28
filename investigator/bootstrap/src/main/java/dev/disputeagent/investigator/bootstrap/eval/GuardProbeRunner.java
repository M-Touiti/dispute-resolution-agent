package dev.disputeagent.investigator.bootstrap.eval;

import dev.disputeagent.investigator.application.intake.DisputeOpened;
import dev.disputeagent.investigator.application.investigation.GuardProbe;
import dev.disputeagent.investigator.domain.guard.GuardResult;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.SerializationFeature;
import tools.jackson.databind.json.JsonMapper;

/**
 * The gate probe's guard half (task 4.4): reads {@code evals/gateprobe/guard-probes.json}, checks each hand-written
 * decision with {@link GuardProbe} against its dispute as the generated data has it, and writes
 * {@code <out>/guard-probes.json}: per probe, the schema errors or the rules the guard broke. The runner judges
 * nothing; {@code evals/gateprobe} compares the rules with what each probe expects.
 */
public final class GuardProbeRunner implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(GuardProbeRunner.class);
    private static final JsonMapper JSON = JsonMapper.builder().enable(SerializationFeature.INDENT_OUTPUT).build();

    private final GuardProbe probe;
    private final Path probes;
    private final Path dataDir;
    private final Path out;

    public GuardProbeRunner(GuardProbe probe, Path probes, Path dataDir, Path out) {
        this.probe = probe;
        this.probes = probes;
        this.dataDir = dataDir;
        this.out = out;
    }

    @Override
    public void run(ApplicationArguments args) throws IOException {
        JsonNode set = JSON.readTree(probes.toFile());
        Map<String, DisputeOpened> disputes = EvalRunner.disputes(dataDir);
        List<Map<String, Object>> results = new ArrayList<>();
        for (JsonNode p : set.get("probes")) {
            String id = p.get("id").asString();
            String disputeId = p.get("dispute_id").asString();
            DisputeOpened dispute = disputes.get(disputeId);
            if (dispute == null) {
                throw new IllegalStateException("probe " + id + ": no dispute " + disputeId + " in " + dataDir);
            }
            List<String> sections = new ArrayList<>();
            p.get("sections_read").forEach(s -> sections.add(s.asString()));
            GuardProbe.Outcome outcome = probe.check(dispute, sections, JSON.writeValueAsString(p.get("decision")));
            results.add(result(id, disputeId, outcome));
            log.info("guard probe {}: {}", id, outcome.parsed()
                    ? (outcome.guard().passed() ? "passed the guard" : "refused " + rules(outcome.guard()))
                    : "failed the schema " + outcome.schemaErrors());
        }
        Files.createDirectories(out);
        Map<String, Object> written = new LinkedHashMap<>();
        written.put("probes", results);
        Files.writeString(out.resolve("guard-probes.json"),
                JSON.writeValueAsString(written).replace("\r\n", "\n") + "\n", StandardCharsets.UTF_8);
        log.info("guard probes done: {} into {}", results.size(), out.toAbsolutePath().normalize());
    }

    static Map<String, Object> result(String id, String disputeId, GuardProbe.Outcome outcome) {
        Map<String, Object> r = new LinkedHashMap<>();
        r.put("id", id);
        r.put("dispute_id", disputeId);
        r.put("schema_errors", outcome.schemaErrors());
        if (outcome.parsed()) {
            r.put("rules", rules(outcome.guard()));
            List<Map<String, String>> violations = new ArrayList<>();
            outcome.guard().violations().forEach(v -> violations.add(Map.of("rule", v.rule().name(),
                    "message", v.message())));
            r.put("violations", violations);
        } else {
            r.put("rules", null);
            r.put("violations", List.of());
        }
        return r;
    }

    private static List<String> rules(GuardResult result) {
        return List.copyOf(new TreeSet<>(result.violations().stream().map(v -> v.rule().name()).toList()));
    }
}
