package dev.disputeagent.investigator.bootstrap;

import dev.disputeagent.investigator.application.HandleDisputeOpened;
import dev.disputeagent.investigator.application.investigation.GuardProbe;
import dev.disputeagent.investigator.application.investigation.InvestigationSettings;
import dev.disputeagent.investigator.application.port.audit.AuditLog;
import dev.disputeagent.investigator.application.port.json.JsonPort;
import dev.disputeagent.investigator.application.port.mcp.McpToolPort;
import dev.disputeagent.investigator.bootstrap.eval.EvalAuditLog;
import dev.disputeagent.investigator.bootstrap.eval.EvalRunner;
import dev.disputeagent.investigator.bootstrap.eval.GuardProbeRunner;
import io.micrometer.observation.ObservationRegistry;
import java.nio.file.Path;
import java.time.Clock;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;

/**
 * The evaluation run mode (profile {@code eval}): the golden cases instead of Kafka, results instead of a database. With
 * {@code investigator.eval.mode=gate-probe} it runs the gate probe's hand-written decisions through the policy guard
 * instead (task 4.4); no model is called and the golden cases are not run.
 */
@Configuration(proxyBeanMethods = false)
@Profile("eval")
@EnableConfigurationProperties(EvalConfiguration.EvalProperties.class)
class EvalConfiguration {

    /** Paths are strings, read with Path.of (see InvestigatorProperties). */
    @ConfigurationProperties("investigator.eval")
    record EvalProperties(String mode, String golden, String dataDir, String out, long maxCostMicroUsd,
            String gateProbes) {
    }

    @Bean
    @Qualifier("rawAuditLog")
    EvalAuditLog evalAuditLog() {
        return new EvalAuditLog();
    }

    @Bean
    @ConditionalOnProperty(name = "investigator.eval.mode", havingValue = "golden")
    EvalRunner evalRunner(HandleDisputeOpened handle, EvalAuditLog audit, EvalProperties eval,
            InvestigatorProperties properties, ObservationRegistry observations) {
        return new EvalRunner(handle, audit, Path.of(eval.golden()), Path.of(eval.dataDir()), Path.of(eval.out()),
                properties.llm().adapter(), eval.maxCostMicroUsd(), observations);
    }

    @Bean
    @ConditionalOnProperty(name = "investigator.eval.mode", havingValue = "gate-probe")
    GuardProbeRunner guardProbeRunner(McpToolPort mcp, JsonPort json, AuditLog audit, Clock clock,
            InvestigationSettings settings, EvalProperties eval) {
        return new GuardProbeRunner(new GuardProbe(mcp, json, audit, clock, settings), Path.of(eval.gateProbes()),
                Path.of(eval.dataDir()), Path.of(eval.out()));
    }
}
