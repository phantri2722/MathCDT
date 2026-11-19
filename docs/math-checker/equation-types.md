# Equation types for step checking

Two steps are equivalent when they have exactly the same solutions in the exercise's domain. All examples below use one real variable, `x`.

The proposed types are ranked from easier to harder by estimated engineering difficulty.

| Covered | Rank | Equation type | Example | What to verify |
| --- | --- | --- | --- | --- |
| ☑ | — | Linear equations | `2(x + 3) = 10` | Compare solution sets exactly after reducing each side to `ax + b`. Rewriting the example as `2x + 6 = 10` preserves `x = 2`. Writing `2x + 3 = 10` changes the solution to `x = 7/2`. |
| ☐ | 1 | Quadratic equations | `x² = 9` | Compare up to two distinct real roots exactly, including irrational roots. Rewriting this example as `x = 3` loses the root −3. |
| ☐ | 2 | Absolute value of a linear expression | `abs(2x − 1) = 5` | Combine the solutions of both linear cases. Here the roots are −2 and 3. A negative constant on the right gives an empty solution set. |
| ☐ | 3 | Higher-degree polynomials that factor into linear or quadratic factors | `(x − 1)²(x + 2) = 0` | Compare distinct roots across factors. Removing one copy of the repeated factor preserves both roots. Removing both copies loses 1. |
| ☐ | 4 | Rational equations | `(x² − 1)/(x − 1) = 2` | Preserve values excluded by the original denominators. Canceling the factor and writing `x + 1 = 2` introduces 1, which was excluded. |
| ☐ | 5 | Radical equations | `√(x + 2) = x` | Account for the domain and sign of the square root. Squaring gives candidates −1 and 2, but only 2 satisfies the original equation. |
| ☐ | 6 | Exponential and logarithmic equations | `log(x − 1) + log(x + 1) = log(3)` | Check the conditions for each transformation. Combining the logarithms requires retaining the original restriction `x > 1`, or −2 becomes an extra solution. |
| ☐ | 7 | Trigonometric equations | `sin(x) = 0` | Compare entire periodic solution sets. The roots here are integer multiples of π. If the exercise specifies an interval, its endpoints determine which roots count. |

For linear equations, the checker supports parentheses, fractions, finite decimals, and terms containing `x` on both sides. Students can multiply by a constant or divide by a nonzero constant. The checker recognizes one solution, no solutions, or every real number. [Supported notation and result statuses](v1.md)
