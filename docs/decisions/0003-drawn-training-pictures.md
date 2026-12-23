# 3. Drawn gauges for training, real photos for the test

**Decision.** The reader learns from 62,000 drawn gauges and a smaller set of real photos. It is judged on real
photos that it has never seen, and on a separate set of drawn ones.

**Why.** Marking seven points on tens of thousands of photos by hand is not possible for one person. A drawing program
knows every point exactly, and it can draw what is rare in photos: a needle at the end of the scale, glare, scratches,
a view from the side.

**What to be careful about.** Good results on drawings say little about the real world, so both are reported side by
side. Many real photos show a needle at rest on zero, and a program that always says "zero" would look good. That is
why moved needles are reported separately, next to this lazy answer.

**Cost.** Everything the drawing program does not know, the reader has never seen: digital displays, two needles,
square dials.
