/** Uppercase the mathematical variable without changing words such as “xem” or “xử”. */
export function displayMathVariables(value: string): string {
  return value.replace(/(^|[^\p{L}\p{M}_])x(?=$|[^\p{L}\p{M}_])/gu, "$1X");
}
