const TEX_WORDS: Record<string, string> = {
  and: "\\ \\text{và}\\ ",
  or: "\\ \\text{hoặc}\\ ",
  nounand: "\\ \\text{và}\\ ",
  nounor: "\\ \\text{hoặc}\\ ",
  "%i": "i",
  "%pi": "\\pi ",
  pi: "\\pi ",
  "%e": "e",
  "e": "e",
  ln: "\\ln",
  lg: "\\lg",
  sin: "\\sin",
  cos: "\\cos",
  tan: "\\tan",
  exp: "\\exp",
  union: "\\cup",
  intersection: "\\cap",
  setdifference: "\\setminus",
  emptyset: "\\varnothing ",
  universalset: "\\mathbb{R}",
  inf: "\\infty ",
  minf: "-\\infty ",
};
const TEX_OPS: Record<string, string> = {
  "<=": "\\le ",
  ">=": "\\ge ",
  "#": "\\ne ",
  ",": ",\\ ",
  "{": "\\{",
  "}": "\\}",
  ".": "\\cdot ",
};

const TWO_ARG_TEX: Record<string, (a: string, b: string) => string> = {
  binomial: (n, k) => `\\binom{${n}}{${k}}`,
  C: (n, k) => `\\binom{${n}}{${k}}`,
  logbase: (x, b) => `\\log_{${b}}\\left(${x}\\right)`,
  union: (a, b) => `${a} \\cup ${b}`,
  intersection: (a, b) => `${a} \\cap ${b}`,
  setdifference: (a, b) => `${a} \\setminus ${b}`,
};

/** TeX for a Maxima expression, or null when it contains unsupported tokens. */
export function maximaToTex(src: string): string | null {
  const tokens: string[] = [];
  const re = /\s*(\d+(?:\.\d+)?|%?[A-Za-z_]\w*|<=|>=|[-+*/^()=<>#,[\]{}.!])/y;
  const text = src.trim();
  while (re.lastIndex < text.length) {
    const m = re.exec(text);
    if (!m) return null;
    tokens.push(m[1]);
  }
  let i = 0;
  const word = (t: string) =>
    TEX_WORDS[t] ?? (t.length === 1 || /^\d/.test(t) ? t : `\\mathrm{${t}}`);
  let sole = "";
  const isTwoArgFn = (t: string) => Object.hasOwn(TWO_ARG_TEX, t);
  const isNamedCall = (t: string) =>
    t === "sqrt" || t === "abs" || t === "gcd" || t === "lcm" || isTwoArgFn(t);
  function call(t: string): { tex: string; bare: string | null } | null {
    if (t !== "(") i++;
    if (isTwoArgFn(t) || t === "gcd" || t === "lcm") {
      const args = groupArgs();
      if (args === null) return null;
      if (isTwoArgFn(t) && args.length === 2) {
        return { tex: TWO_ARG_TEX[t](args[0], args[1]), bare: null };
      }
      if (t === "gcd") return { tex: `\\gcd\\left(${args.join(",\\ ")}\\right)`, bare: null };
      if (t === "lcm") return { tex: `\\operatorname{lcm}\\left(${args.join(",\\ ")}\\right)`, bare: null };
      return { tex: `${word(t)}\\left(${args.join(",\\ ")}\\right)`, bare: null };
    }
    const inner = group();
    if (inner === null) return null;
    if (t === "sqrt") return { tex: `\\sqrt{${inner}}`, bare: null };
    if (t === "abs") return { tex: `\\left|${inner}\\right|`, bare: null };
    return { tex: `\\left(${inner}\\right)`, bare: sole };
  }
  const isCall = (t: string) =>
    t === "(" || (isNamedCall(t) && tokens[i] === "(");
  function exponent(): string | null {
    const next = tokens[i++];
    return next === "("
      ? group()
      : next && /^[\w%]/.test(next)
        ? word(next)
        : null;
  }
  function operand(): string | null {
    const t = tokens[i++];
    const head =
      t !== undefined && isCall(t)
        ? call(t)
        : t !== undefined && /^[\w%]/.test(t)
          ? { tex: word(t), bare: null }
          : null;
    if (!head) return null;
    let { tex, bare } = head;
    while (tokens[i] === "^") {
      i++;
      const e = exponent();
      if (e === null) return null;
      tex += `^{${e}}`;
      bare = null;
    }
    return bare ?? tex;
  }
  function seq(stopOnTopLevelComma = false): string | null {
    let out = "";
    let start = -1;
    let bare: string | null = null;
    let braceDepth = 0;
    while (
      i < tokens.length &&
      tokens[i] !== ")" &&
      !(stopOnTopLevelComma && braceDepth === 0 && tokens[i] === ",")
    ) {
      const t = tokens[i++];
      if (t === "{" || t === "[") braceDepth += 1;
      else if ((t === "}" || t === "]") && braceDepth > 0) braceDepth -= 1;
      if (t === "/") {
        const den = start < 0 ? null : operand();
        if (den === null) return null;
        out = `${out.slice(0, start)}\\frac{${bare ?? out.slice(start)}}{${den}}`;
        bare = null;
      } else if (isCall(t)) {
        const c = call(t);
        if (c === null) return null;
        start = out.length;
        bare = c.bare;
        out += c.tex;
      } else if (t === "^") {
        const e = exponent();
        if (e === null) return null;
        bare = null;
        out += `^{${e}}`;
      } else {
        start = /^[\w%]/.test(t) ? out.length : -1;
        bare = null;
        out +=
          t === "*"
            ? /^[\d.]/.test(tokens[i] ?? "")
              ? "\\cdot "
              : ""
            : (TEX_OPS[t] ?? (/^[\w%]/.test(t) ? word(t) : t));
      }
    }
    sole = start === 0 && bare !== null ? bare : out;
    return out;
  }
  function group(): string | null {
    const inner = seq();
    if (inner === null || tokens[i] !== ")") return null;
    i++;
    return inner;
  }
  function groupArgs(): string[] | null {
    const args: string[] = [];
    while (true) {
      const arg = seq(true);
      if (arg === null) return null;
      args.push(arg);
      if (tokens[i] === ",") {
        i++;
        continue;
      }
      if (tokens[i] === ")") {
        i++;
        return args;
      }
      return null;
    }
  }
  const out = seq();
  return out !== null && i === tokens.length ? out : null;
}

/** Convert MathLive's ascii-math output into Maxima syntax (converting |...| to abs(...)). */
export function mathliveToMaxima(ascii: string): string {
  const text = ascii.replace(/\s+/g, " ").trim();
  let out = "";
  let open = 0;
  for (const ch of text) {
    if (ch !== "|") {
      out += ch;
      continue;
    }
    const opens = !open || /[-+*/^(=<>,]$/.test(out.trimEnd());
    out += opens ? "abs(" : ")";
    open += opens ? 1 : -1;
  }
  const finalText = (open ? text : out)
    .replace(/"(gcd|lcm|sqrt|abs|binomial|C|ln|lg|logbase|sin|cos|tan|exp|union|intersection|setdifference)"/g, "$1")
    .replace(/[⋅×·]/g, "*");
  return finalText
    .replace(/\b(gcd|lcm|sqrt|abs|binomial|C|ln|lg|logbase|sin|cos|tan|exp|union|intersection|setdifference)\s+\(/g, "$1(")
    .replace(/(?<![A-Za-z_])(\d+(?:\.\d+)?)(?=[A-Za-z])/g, "$1*");
}
