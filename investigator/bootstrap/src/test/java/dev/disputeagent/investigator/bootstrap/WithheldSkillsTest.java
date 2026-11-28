package dev.disputeagent.investigator.bootstrap;

import static org.assertj.core.api.Assertions.assertThat;

import dev.disputeagent.investigator.adapters.skills.FileSkillLibrary;
import dev.disputeagent.investigator.application.investigation.InvestigateDispute;
import dev.disputeagent.investigator.application.investigation.InvestigationSettings;
import dev.disputeagent.investigator.application.port.llm.Effort;
import dev.disputeagent.investigator.application.port.skills.SkillLibrary;
import dev.disputeagent.investigator.domain.guard.PolicyLimits;
import dev.disputeagent.investigator.domain.investigation.LoopBudget;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The guard counterfactual's switch (task 4.5). Off, which is the default, the investigation's system prompt is the
 * one every recorded fixture holds, byte for byte, so the replay evaluation still hits every fixture. On, the model is
 * given no skills: no skill index in the prompt, and nothing else in the prompt changes.
 */
class WithheldSkillsTest {

    static final Path FIXTURES = Path.of("../../evals/fixtures/llm");
    static final Path SKILLS = Path.of("../../skills");
    static final JsonMapper JSON = JsonMapper.builder().build();

    final ApplicationContextRunner context = new ApplicationContextRunner()
            .withUserConfiguration(EvalConfiguration.WithheldSkills.class);

    static String systemPrompt(SkillLibrary skills) {
        var settings = new InvestigationSettings("investigator", Effort.MEDIUM, 16_000, "triage", Effort.LOW, 1_000,
                new LoopBudget(8, 20, 200_000, Duration.ofMinutes(5)), PolicyLimits.DEFAULT, 1);
        return new InvestigateDispute(null, null, null, null, null, null, settings, skills).systemPrompt();
    }

    /** The system prompt of every recorded investigation request (those that offer {@code load_skill}). */
    static List<String> recordedPrompts() throws IOException {
        try (Stream<Path> files = Files.list(FIXTURES)) {
            return files.filter(f -> f.toString().endsWith(".json")).map(f -> {
                JsonNode request = JSON.readTree(f.toFile()).get("request");
                boolean investigation = false;
                for (JsonNode tool : request.get("tools")) {
                    investigation |= "load_skill".equals(tool.get("name").asString());
                }
                return investigation ? request.get("system").get(0).get("text").asString() : null;
            }).filter(p -> p != null).distinct().toList();
        }
    }

    @Test
    void offByDefaultTheSystemPromptIsTheOneEveryFixtureRecorded() throws IOException {
        context.run(c -> assertThat(c).doesNotHaveBean(SkillLibrary.class));
        context.withPropertyValues("investigator.eval.withhold-skills=false")
                .run(c -> assertThat(c).doesNotHaveBean(SkillLibrary.class));

        List<String> recorded = recordedPrompts();
        assertThat(recorded).hasSize(1);
        assertThat(systemPrompt(new FileSkillLibrary(SKILLS))).isEqualTo(recorded.getFirst());
    }

    @Test
    void onTheModelGetsNoSkillsAndThePromptLosesOnlyTheSkillIndex() throws IOException {
        context.withPropertyValues("investigator.eval.withhold-skills=true").run(c -> {
            assertThat(c).hasSingleBean(SkillLibrary.class);
            assertThat(c.getBean(SkillLibrary.class).skills()).isEmpty();
        });

        String withheld = systemPrompt(List::of);
        String recorded = recordedPrompts().getFirst();
        assertThat(withheld).doesNotContain("## Skills");
        assertThat(recorded).startsWith(withheld);
        assertThat(recorded.substring(withheld.length())).startsWith("\n\n## Skills\n");
    }
}
