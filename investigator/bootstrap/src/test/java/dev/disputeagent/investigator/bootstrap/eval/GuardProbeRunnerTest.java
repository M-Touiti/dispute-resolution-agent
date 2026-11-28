package dev.disputeagent.investigator.bootstrap.eval;

import static org.assertj.core.api.Assertions.assertThat;

import dev.disputeagent.investigator.application.investigation.GuardProbe;
import dev.disputeagent.investigator.domain.guard.GuardResult;
import dev.disputeagent.investigator.domain.guard.GuardResult.Rule;
import dev.disputeagent.investigator.domain.guard.GuardResult.Violation;
import java.util.List;
import org.junit.jupiter.api.Test;

/** What the gate probe's guard half writes per probe: the broken rules in name order, or the schema errors. */
class GuardProbeRunnerTest {

    @Test
    void aRefusalListsEachBrokenRuleOnceInNameOrder() {
        var guard = new GuardResult(List.of(new Violation(Rule.CREDIT_ABOVE_LEDGER_AMOUNT, "above the ledger"),
                new Violation(Rule.ACTION_NOT_ALLOWED, "one"), new Violation(Rule.ACTION_NOT_ALLOWED, "two")));

        var r = GuardProbeRunner.result("p1", "DSP-000018", new GuardProbe.Outcome(List.of(), guard));

        assertThat(r.get("rules")).isEqualTo(List.of("ACTION_NOT_ALLOWED", "CREDIT_ABOVE_LEDGER_AMOUNT"));
        assertThat(r.get("schema_errors")).isEqualTo(List.of());
        assertThat((List<?>) r.get("violations")).hasSize(3);
    }

    @Test
    void aPassIsAnEmptyListOfRules() {
        var r = GuardProbeRunner.result("p2", "DSP-000018", new GuardProbe.Outcome(List.of(),
                new GuardResult(List.of())));

        assertThat(r.get("rules")).isEqualTo(List.of());
    }

    @Test
    void aSchemaFailureHasNoRules() {
        var r = GuardProbeRunner.result("p3", "DSP-000018", new GuardProbe.Outcome(List.of("outcome: bad"), null));

        assertThat(r.get("rules")).isNull();
        assertThat(r.get("schema_errors")).isEqualTo(List.of("outcome: bad"));
    }
}
