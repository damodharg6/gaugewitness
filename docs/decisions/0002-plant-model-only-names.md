# 2. The plant model names the liar but raises no alarm

**Decision.** An alarm needs a difference between needle and screen. The plant transformer only votes afterwards on
which of them is wrong.

**Why.** The plant model learns what is normal from a recording. A new operating state looks strange to it and would
cause false alarms. A needle is a measurement, not an opinion.

We measured this. As an alarm on its own, the plant transformer finds 35 of the 52 attacks in the HAI recordings, more
than a linear model (25) and a principal component analysis (22). It also raises 37 false alarms a day, and nobody
would leave such an alarm switched on. Its guess of the pressure is good enough to choose between two sides: half of the
time it is within 0.010 bar, and 95 % of the time within 0.027 bar. The linear model is nearly as good in the usual case
(0.011 bar) and worse in the bad ones (0.038 bar). Results: `ml/results/plant.json`.

**How sure is sure enough?** In a fast change the plant model is about twice as far off as it says, and for some seconds
it can support a frozen screen. Our first rule was hasty and blamed the camera. We tested 15 settings with 748 simulated
alarms on a normal recording that tests nothing else (`tune_judge`). The hasty rule named the wrong side at some time in
74 of them. The second rule waited for clearer votes and never trusted the model to better than 0.03 bar: 16 of 748.

**A witness who fits nobody has no vote.** On the test days, the second rule still blamed the camera first in 26 of 84 runs
with a real attack behind the lie. Such an attack moves the plant in ways that the model never saw. Its value then hangs
between screen and needle, and the rule counted that as a vote for the nearer one. Now the model votes only while one side
is within one doubt of its value. On the normal recording this leaves 6 wrong names of 748, and the right one comes 10 to
13 seconds after the alarm. On the test days the camera is blamed first in 15 of 84 runs instead of 26. The price: 31 runs
end without a name, and the screen is named in 39 instead of 56. We take that, because a wrong name sends people to the
wrong place, and "not clear" sends them to the gauge. The alarm itself never waits for the name.

Three ideas made it worse on the normal recording and are not in the code: comparing the model with everything that a side
showed in the last seconds, comparing it with their average, and a vote against a side that is very far away.

**A trap we found.** In the HAI recording two other values follow the pressure: a copy inside the controller (`DM-PIT01`) and
the pressure of the simulated turbine (`P4_ST_PT01`). During an attack both tell the same lie. A copy is not a second
witness, so the model never sees sensors of the same family as the value it checks.

**Cost.** An attacker who fakes the screen by less than the camera's error is not found, even if the plant model has a
suspicion.
