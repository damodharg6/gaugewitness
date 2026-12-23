# 1. Points and geometry, not one number

**Decision.** The network marks seven points: the needle's centre and tip, and the scale at 0, ¼, ½, ¾ and the end.
Plain geometry turns them into the reading. The network also gives a direct guess, which is only a second opinion.

**Why.** An operator can check seven points at a glance, and nobody can check a bare number. Geometry also works for
a scale with other numbers, without new training. And it knows its own error: moving each point by its uncertainty
shows how much the reading changes.

**What else was possible.** Predicting the number directly (simple, but a black box and tied to one scale), or
classical image processing with circles and lines (fast, but breaks with dirt and with a view from the side).

**Cost.** Seven good points are needed. If one is hidden, there is no reading. That is wanted: the system says "not
readable" instead of guessing.
