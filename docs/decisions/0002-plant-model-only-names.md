# 2. The plant model names the liar but raises no alarm

**Decision.** An alarm needs a difference between needle and screen. The plant transformer only votes afterwards on
which of them is wrong.

**Why.** The plant model learns what is normal from a recording. A new operating state looks strange to it and would
cause false alarms. A needle is a measurement, not an opinion.

**A trap we found.** In the HAI recording two other values follow the pressure: a copy inside the controller (`DM-PIT01`) and
the pressure of the simulated turbine (`P4_ST_PT01`). During an attack both tell the same lie. A copy is not a second
witness, so the model never sees sensors of the same family as the value it checks.

**Cost.** An attacker who fakes the screen by less than the camera's error is not found, even if the plant model has a
suspicion.
