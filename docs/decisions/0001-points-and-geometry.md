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

**Learned later.** The network marks a needle in every picture, even in the black one of a covered lens. So a picture
with almost no contrast is refused before anybody asks the network. And its small error depends on where the needle
stands: on the dark and dirty glass it is about 0.02 bar higher above 1.3 bar. A camera that was installed while the needle stood low
can raise a false alarm later. We measured this with 72 installations (`ai/results/install.json`); a longer installation
did not help. One constant offset cannot correct this. An offset for several places of the needle is the next thing to try.
