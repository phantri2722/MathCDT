import { createEquationField } from "../../src/features/math-symbol/field";
import { readEquationText } from "../../src/features/math-symbol/submission";
import type { MathfieldElement } from "mathlive";

const editor = document.querySelector("#editor")!;
const toggle = document.querySelector<HTMLButtonElement>("#mount")!;
const form = document.querySelector("form")!;
const output = document.querySelector("output")!;
const field = await createEquationField("Equation");
editor.append(field);
toggle.textContent = "Unmount field";
toggle.addEventListener("click", async () => {
  if (editor.firstChild) {
    editor.replaceChildren();
  } else {
    editor.append(await createEquationField("Equation"));
  }
  toggle.textContent = editor.firstChild ? "Unmount field" : "Mount field";
});
type PracticeTarget = { attemptId: string; position: number; version: string; csrf: string };
type StepRequest = {
  position: number;
  equation_text: string;
  client_submission_key: string;
  expected_state_version: string;
};

let target: PracticeTarget | undefined;
let pending: StepRequest | undefined;
let sending = false;
const retry = document.querySelector<HTMLButtonElement>("#retry")!;

// This transport belongs to the fixture. Production will use the practice client.
document.addEventListener("practice-target", (event) => {
  target = (event as CustomEvent<PracticeTarget>).detail;
  pending = undefined;
  retry.hidden = true;
});

async function sendStep() {
  if (!target || !pending || sending) return;
  const url = `/api/v1/attempts/${target.attemptId}`;
  sending = true;
  retry.hidden = true;
  try {
    const response = await fetch(`${url}/steps`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": target.csrf },
      body: JSON.stringify(pending),
    });
    if (response.status === 409) {
      const refreshed = await fetch(url);
      if (!refreshed.ok) throw new Error("Could not refresh the attempt");
      target.version = (await refreshed.json()).state_version;
      pending = undefined;
      output.textContent = "The attempt changed. Review your draft before submitting again.";
    } else {
      if (!response.ok) throw new Error("Step request failed");
      const state = await response.json();
      const checkId = state.current_path.check_ids[pending.position - 1];
      const check = state.checks.find((check: { id: string }) => check.id === checkId);
      target.version = state.state_version;
      pending = undefined;
      output.textContent = check.feedback;
    }
  } catch {
    retry.hidden = false;
    output.textContent = "Submission could not be confirmed. Retry the saved request.";
  } finally {
    sending = false;
  }
}

retry.addEventListener("click", sendStep);
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (pending || sending) return;
  const field = editor.querySelector<MathfieldElement>("math-field");
  if (!field) return;
  const result = readEquationText(field);
  output.textContent = result.ok ? result.equationText : result.message;
  if (!result.ok || !target) return;
  pending = {
    position: target.position,
    equation_text: result.equationText,
    client_submission_key: crypto.randomUUID(),
    expected_state_version: target.version,
  };
  await sendStep();
});
