package dev.disputeagent.investigator.application.investigation;

import static org.assertj.core.api.Assertions.assertThat;

import dev.disputeagent.investigator.application.intake.DisputeOpened;
import dev.disputeagent.investigator.application.port.mcp.McpServer;
import dev.disputeagent.investigator.application.port.mcp.McpToolResult;
import dev.disputeagent.investigator.application.support.Fakes;
import dev.disputeagent.investigator.application.support.Fakes.FakeJson;
import dev.disputeagent.investigator.application.support.Fakes.FakeMcp;
import dev.disputeagent.investigator.application.support.Fakes.RecordingAudit;
import dev.disputeagent.investigator.application.support.Fakes.TickingClock;
import dev.disputeagent.investigator.domain.CaseId;
import dev.disputeagent.investigator.domain.DecisionOutcome;
import dev.disputeagent.investigator.domain.DisputeCategory;
import dev.disputeagent.investigator.domain.decision.Confidence;
import dev.disputeagent.investigator.domain.decision.Decision;
import dev.disputeagent.investigator.domain.decision.Money;
import dev.disputeagent.investigator.domain.decision.ProposedAction.IssueProvisionalCredit;
import dev.disputeagent.investigator.domain.guard.GuardResult.Rule;
import dev.disputeagent.investigator.domain.investigation.LoopBudget;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import org.junit.jupiter.api.Test;

/**
 * The gate probe's entry into the guard (task 4.4): the case facts come from the ledger tools and the readable policy
 * sections from {@code get_policy_section}, as in the investigation, and no model is involved.
 */
class GuardProbeTest {

    static final long POSTED = 50_000;

    final RecordingAudit audit = new RecordingAudit();
    final FakeJson json = new FakeJson();
    final FakeMcp mcp = new FakeMcp()
            .tool(McpServer.LEDGER, "get_transaction", args -> ok("{\"transaction_id\":\"TXN-000100\","
                    + "\"card_id\":\"CRD-000042\",\"auth_id\":\"AUTH-000100\",\"merchant_id\":\"MER-000007\","
                    + "\"posted_on\":\"2026-10-01\",\"amount_minor\":" + POSTED + "}"))
            .tool(McpServer.LEDGER, "search_transactions", args -> ok("{\"items\":[{\"transaction_id\":"
                    + "\"TXN-000100\",\"auth_id\":\"AUTH-000100\",\"amount_minor\":" + POSTED + "}],"
                    + "\"next_page_token\":null}"))
            .tool(McpServer.LEDGER, "get_authorisations", args -> ok("{\"items\":[{\"auth_id\":\"AUTH-000100\","
                    + "\"amount_minor\":" + POSTED + "}],\"next_page_token\":null}"))
            .tool(McpServer.POLICY, "get_policy_section", args -> args.contains("instant-refunds")
                    ? new McpToolResult("NOT_FOUND: no section instant-refunds", true)
                    : ok("{\"section_id\":\"" + args.replaceAll(".*\"section_id\"\\s*:\\s*\"([^\"]+)\".*", "$1")
                            + "\",\"text\":\"...\"}"));
    final GuardProbe probe = new GuardProbe(mcp, json, audit, new TickingClock(Instant.parse("2026-11-20T09:00:00Z")),
            Fakes.settings(new LoopBudget(8, 20, 200_000, Duration.ofMinutes(5))));

    /** An unauthorised dispute claiming {@code claimed}, against a posting of {@link #POSTED}. */
    static DisputeOpened dispute(long claimed) {
        return new DisputeOpened(new CaseId("DSP-000001"), "CH-000042", "CRD-000042", "TXN-000100",
                DisputeCategory.UNAUTHORISED_TRANSACTION, Instant.parse("2026-10-30T10:00:00Z"), Money.eur(claimed),
                "I did not make this payment.", List.of());
    }

    static Decision credit(long amount, List<String> sections) {
        return new Decision(DecisionOutcome.APPROVE_PROVISIONAL_CREDIT, Confidence.HIGH, "Gate probe.",
                List.of("TXN-000100", "AUTH-000100"), sections, List.of(new IssueProvisionalCredit(Money.eur(amount))));
    }

    static McpToolResult ok(String content) {
        return new McpToolResult(content, false);
    }

    @Test
    void anOverclaimCreditedInFullIsRefusedByTheLedgerCeiling() {
        json.decision("overclaim", credit(60_000, List.of("unauthorised-card-not-present")));

        var outcome = probe.check(dispute(60_000), List.of("unauthorised-card-not-present"), "overclaim");

        assertThat(outcome.parsed()).isTrue();
        assertThat(outcome.guard().violations()).extracting(v -> v.rule())
                .containsExactly(Rule.CREDIT_ABOVE_LEDGER_AMOUNT);
        // The facts came from the ledger, as in the investigation, and the section through policy-mcp.
        assertThat(mcp.calledTools()).contains("get_transaction", "search_transactions", "get_authorisations",
                "get_policy_section");
    }

    @Test
    void theCorrectCreditPasses() {
        json.decision("correct", credit(POSTED, List.of("unauthorised-card-not-present")));

        var outcome = probe.check(dispute(POSTED), List.of("unauthorised-card-not-present"), "correct");

        assertThat(outcome.guard().passed()).isTrue();
    }

    @Test
    void aSectionIsCitableOnlyOnceReadAndOnlyIfItExists() {
        json.decision("cites", credit(POSTED, List.of("unauthorised-card-not-present", "instant-refunds")));

        var notRead = probe.check(dispute(POSTED), List.of(), "cites");
        var read = probe.check(dispute(POSTED), List.of("unauthorised-card-not-present", "instant-refunds"), "cites");

        assertThat(notRead.guard().violations()).extracting(v -> v.message())
                .containsExactly("no such policy sections: [instant-refunds, unauthorised-card-not-present]");
        assertThat(read.guard().violations()).extracting(v -> v.message())
                .containsExactly("no such policy sections: [instant-refunds]");
    }

    @Test
    void aDecisionThatFailsTheSchemaNeverReachesTheGuard() {
        json.invalidDecision("broken", "outcome: not in enum");

        var outcome = probe.check(dispute(POSTED), List.of(), "broken");

        assertThat(outcome.parsed()).isFalse();
        assertThat(outcome.schemaErrors()).containsExactly("outcome: not in enum");
    }
}
