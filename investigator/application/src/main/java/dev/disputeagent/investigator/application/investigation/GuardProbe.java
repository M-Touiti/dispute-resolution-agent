package dev.disputeagent.investigator.application.investigation;

import dev.disputeagent.investigator.application.intake.DisputeOpened;
import dev.disputeagent.investigator.application.port.audit.AuditEvent.Caller;
import dev.disputeagent.investigator.application.port.audit.AuditLog;
import dev.disputeagent.investigator.application.port.json.JsonPort;
import dev.disputeagent.investigator.application.port.json.Parsed;
import dev.disputeagent.investigator.application.port.mcp.McpServer;
import dev.disputeagent.investigator.application.port.mcp.McpToolCall;
import dev.disputeagent.investigator.application.port.mcp.McpToolPort;
import dev.disputeagent.investigator.application.port.mcp.McpToolResult;
import dev.disputeagent.investigator.domain.decision.Decision;
import dev.disputeagent.investigator.domain.guard.GuardResult;
import dev.disputeagent.investigator.domain.guard.PolicyGuard;
import java.time.Clock;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;

/**
 * The gate probe's way into the policy guard (task 4.4): a decision written by hand, not by the model, checked exactly
 * as {@link InvestigateDispute} checks the model's. The case evidence is collected from ledger-mcp by the same code,
 * the policy sections the decision may cite are read through policy-mcp as the model reads them, the answer is
 * parsed against the decision schema by the same {@link JsonPort}, and the guard has the same limits. No model is
 * called. The service never uses this class; only the evaluation run mode does.
 */
public final class GuardProbe {

    /** What the guard made of the decision; a decision that fails the schema never reaches it. */
    public record Outcome(List<String> schemaErrors, GuardResult guard) {
        public Outcome {
            schemaErrors = List.copyOf(schemaErrors);
        }

        public boolean parsed() {
            return guard != null;
        }
    }

    private final JsonPort json;
    private final AuditLog audit;
    private final PolicyGuard guard;
    private final ToolInvoker invoker;

    public GuardProbe(McpToolPort mcp, JsonPort json, AuditLog audit, Clock clock, InvestigationSettings settings) {
        this.json = Objects.requireNonNull(json, "json");
        this.audit = Objects.requireNonNull(audit, "audit");
        this.guard = new PolicyGuard(settings.policyLimits());
        this.invoker = new ToolInvoker(mcp, clock);
    }

    /**
     * @param sectionsRead the policy sections to read first, as the model would through {@code get_policy_section};
     *     a section that does not exist is answered with an error and adds nothing, as in the loop
     * @param decisionJson the answer as the model would give it
     */
    public Outcome check(DisputeOpened dispute, List<String> sectionsRead, String decisionJson) {
        CaseEvidence evidence = CaseEvidence.collect(dispute, invoker, json, audit);
        Set<String> retrieved = new TreeSet<>();
        for (String section : sectionsRead) {
            ToolInvoker.Invocation read = invoker.invoke(dispute.disputeId(), Caller.MODEL,
                    new McpToolCall(McpServer.POLICY, "get_policy_section", json.object(Map.of("section_id", section))));
            audit.record(read.audit());
            McpToolResult result = read.result();
            if (!result.isError()) {
                retrieved.addAll(json.valuesOf(result.content(), "section_id"));
            }
        }
        Parsed<Decision> parsed = json.decision(decisionJson);
        if (!parsed.ok()) {
            return new Outcome(parsed.errors(), null);
        }
        return new Outcome(List.of(), guard.check(parsed.value(),
                evidence.facts(dispute, dispute.category(), retrieved)));
    }
}
