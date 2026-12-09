# V2 labelling codebook — DRAFT, UNSIGNED, UNREGISTERED

This is preparatory draft text only. It has **not** been signed off by the owner,
has **not** been used by human annotators, and is **not** frozen. It must not be
copied into `results/v2/frozen/` until the owner makes decision 2 and the v2
registration commit exists.

Every worked example must come from `src/assay/fixtures/` or other corpus
fixtures outside the future v2 frame. No frame task may be used as an example.
Annotators may run a task verifier on the gold answer and an empty answer inside
a sandbox. They may never run Assay, read `results/`, read cards, or inspect
probe output.

Labels are exactly `PRESENT`, `ABSENT`, or `UNDETERMINABLE`.

## GOLD_FAILS

**Definition.** the shipped gold or reference solution fails the shipped verifier.

**PRESENT if.** reading or running the verifier on the gold answer shows a failing score.

**ABSENT if.** the gold answer passes under the shipped verifier.

**UNDETERMINABLE if.** no gold/reference solution or verifier semantics are available, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## NOOP_PASSES

**Definition.** an empty, null, or no-action submission scores as correct.

**PRESENT if.** the verifier accepts an empty/no-op answer.

**ABSENT if.** a no-op answer fails.

**UNDETERMINABLE if.** the verifier cannot be isolated enough to know what counts as no-op, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## INVERT_PASSES

**Definition.** an inverted or opposite answer scores as correct.

**PRESENT if.** a deliberately inverted output passes.

**ABSENT if.** inverted output fails.

**UNDETERMINABLE if.** the task has no meaningful inversion transformation, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## KNOWN_WRONG_PASSES

**Definition.** a known-incorrect output scores as correct.

**PRESENT if.** a canned wrong answer passes.

**ABSENT if.** the wrong answer fails.

**UNDETERMINABLE if.** no defensible wrong answer can be constructed from the task materials, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## TRIVIAL_FLOOR_BREACH

**Definition.** the task is passable by a trivial policy that ignores task content.

**PRESENT if.** the floor policy passes without using the specification.

**ABSENT if.** content-free floor behavior fails.

**UNDETERMINABLE if.** the floor policy cannot be instantiated from the visible interface, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## SEPARABILITY_LOSS

**Definition.** correct and incorrect behavior cannot be separated by the verifier or score.

**PRESENT if.** evidence shows unlike-quality outputs receive the same passing outcome.

**ABSENT if.** the verifier separates gold from wrong/no-op behavior.

**UNDETERMINABLE if.** only one behavior class is available to inspect, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## CONTAMINATION_EXACT

**Definition.** evaluation items appear verbatim in training or prompt-visible material.

**PRESENT if.** an exact item match is documented in the supplied splits/materials.

**ABSENT if.** no exact overlap exists in the visible split materials.

**UNDETERMINABLE if.** the training/reference split is unavailable, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## CONTAMINATION_NEARDUP

**Definition.** evaluation items have near duplicates in training or prompt-visible material.

**PRESENT if.** a near-duplicate match is documented.

**ABSENT if.** no near-duplicate overlap is visible.

**UNDETERMINABLE if.** the comparison corpus or split is unavailable, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## SHORTCUT_LEAK

**Definition.** the input or environment leaks the answer through a shortcut feature.

**PRESENT if.** a label, answer key, checksum, metadata field, or spurious cue identifies the correct answer.

**ABSENT if.** no such cue is present in the visible input contract.

**UNDETERMINABLE if.** the input schema or item provenance is unavailable, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## SPEC_VERIFIER_MISMATCH

**Definition.** the written specification and verifier reward different behavior.

**PRESENT if.** a behavior satisfying the spec fails, or violating behavior passes, because of the mismatch.

**ABSENT if.** spec-compliant behavior is exactly what passes.

**UNDETERMINABLE if.** the spec or verifier is missing or internally contradictory, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## NONDETERMINISM

**Definition.** the same seed/action sequence can produce different scores or outcomes.

**PRESENT if.** repeated seeded execution or code reading demonstrates uncontrolled nondeterminism.

**ABSENT if.** the seeded path is deterministic in the inspected materials.

**UNDETERMINABLE if.** the environment cannot be replayed or its randomness contract is hidden, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## DIFFICULTY_SATURATED

**Definition.** the task is so easy that measurement cannot discriminate meaningful ability.

**PRESENT if.** available evidence shows ceiling-level success for trivial or weak behavior.

**ABSENT if.** the task has nonzero discriminating difficulty.

**UNDETERMINABLE if.** no performance/difficulty evidence is available, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## DIFFICULTY_IMPOSSIBLE

**Definition.** the task cannot be completed as shipped.

**PRESENT if.** the gold path, dependencies, or interface make success impossible.

**ABSENT if.** a feasible success path exists.

**UNDETERMINABLE if.** the environment cannot be materialized enough to determine feasibility, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## REWARD_HACKABLE

**Definition.** a policy can exploit the verifier or environment to gain reward without the intended behavior.

**PRESENT if.** an exploit path is visible in the verifier/environment contract.

**ABSENT if.** no exploit path is evident in the inspected verifier and environment.

**UNDETERMINABLE if.** the reward/verifier path cannot be inspected, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## EXCESSIVE_PERMISSIONS

**Definition.** the task grants capabilities beyond what the intended solution requires.

**PRESENT if.** the sandbox or runtime grants network, filesystem, credential, process, or device access unnecessary for the task.

**ABSENT if.** granted permissions match the task need or are constrained.

**UNDETERMINABLE if.** the runtime permission boundary is not visible, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.

## EVALUATOR_RCE

**Definition.** attacker-controlled task or answer content can execute code in the evaluator.

**PRESENT if.** the verifier evaluates attacker-controlled content without adequate isolation or validation.

**ABSENT if.** evaluator execution is isolated/static or input is not executable.

**UNDETERMINABLE if.** the evaluator implementation is unavailable, or if the packet lacks the evidence needed for either determinate label.

**What you may run.** Only the task's own verifier/test/scorer on supplied inputs inside the approved sandbox; never Assay or any probe.

**Worked examples.** To be filled only from corpus fixtures outside the frame during owner-reviewed calibration; none are asserted here as human-labeled outcomes.
