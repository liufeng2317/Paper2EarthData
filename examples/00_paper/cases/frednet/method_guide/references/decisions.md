# Decisions and their reasons

Where the method left a choice: what we chose, what else was possible, why, and how much the result depends on it.

## decimal-year-basis (step construct; low sensitivity)

- Choice: Use elapsed days divided by 365.25 from each station's first epoch.
- Alternatives: calendar-fraction decimal years; Julian years from a global epoch
- Why: This is stable, translation-invariant and supplies the trend and harmonic phase basis without reducing date precision.

## synchronized-rejection (step construct; medium sensitivity)

- Choice: Reject a day from all components when any component residual exceeds its component-specific 3-WRMS threshold.
- Alternatives: component-specific masks; combined normalized residual threshold
- Why: This directly implements the contract's synchronized iterative day rejection and preserves component comparability.

## diagnostic-subset (step construct; low sensitivity)

- Choice: Plot the first, middle and last stations in manifest order.
- Alternatives: random subset; largest residual scatter
- Why: Manifest-index selection is deterministic and does not tune presentation to fit outcomes.

