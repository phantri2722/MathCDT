import type { MathfieldElement } from "mathlive";

type EquationRead =
  | { ok: true; equationText: string }
  | { ok: false; reason: "empty" | "incomplete" | "tooLong"; message: string };

export function readEquationText(field: MathfieldElement): EquationRead {
  const latex = field.value.trim();
  const reject = (reason: "empty" | "incomplete" | "tooLong", message: string): EquationRead => {
    field.focus();
    return { ok: false, reason, message };
  };

  if (!latex) return reject("empty", "Enter an equation before submitting.");
  if (/\\placeholder\b|(?<!\\)\{\s*\}/.test(latex)) {
    return reject("incomplete", "Fill in all parts of the equation before submitting.");
  }

  const ascii = field.getValue("ascii-math").trim();
  let equationText = ascii;
  // ASCIIMath can discard commands such as \cancel. If the result looks like
  // checker notation, only trust the LaTeX commands covered by that notation.
  const hasOtherCommands = /\\(?!frac\b|dfrac\b|tfrac\b|times\b|cdot\b|div\b|left\b|right\b)/.test(latex);
  const division = ascii.replaceAll(" -: ", " / ");
  // ASCIIMath groups the fraction's operands, but drops the outer grouping
  // needed when the fraction itself is the divisor of an inline division.
  const hasFractionDivisor = /(?:\/|\\div\b)[\s+-]*\\[dt]?frac\b/.test(latex);
  if (!ascii || hasFractionDivisor || /\\cancel\b/.test(latex) ||
      (hasOtherCommands && /^[0-9xX()+*/=.\s-]+$/.test(division))) {
    equationText = latex;
  } else if (!hasOtherCommands) {
    equationText = division;
    // The editor groups both sides of a structured fraction in its export.
    // Make the following multiplication explicit when there is no inline division.
    const latexSides = latex.split("=");
    const asciiSides = division.split("=");
    if (latexSides.length === 2 && asciiSides.length === 2) {
      equationText = asciiSides.map((side, index) =>
        /\\[dt]?frac\b/.test(latexSides[index]) && !/\/|\\div\b/.test(latexSides[index])
          ? side.replace(/\)(?=\s*[xX(])/g, ")*")
          : side,
      ).join("=");
    }
  }
  if ([...equationText].length > 1024) {
    return reject("tooLong", "Shorten the equation to 1,024 characters or fewer before submitting.");
  }
  return { ok: true, equationText };
}
