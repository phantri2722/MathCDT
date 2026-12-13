/** Call after client mount and keep the returned element for the life of the draft. */
export async function createEquationField(label: string, fontsDirectory?: string) {
  const { MathfieldElement } = await import("mathlive");
  if (fontsDirectory !== undefined) MathfieldElement.fontsDirectory = fontsDirectory;
  const field = new MathfieldElement();
  field.setAttribute("aria-label", label);
  field.mathVirtualKeyboardPolicy = "auto";
  return field;
}
