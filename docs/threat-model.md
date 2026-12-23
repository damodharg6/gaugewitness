# Threat model

## What is protected

The operator's true picture of one pressure. If it is wrong, people act wrongly or not at all.

## Who attacks

Somebody who already controls the control network: the engineering computer, the controller or the screen. This
attacker can change any value that is sent over that network, can record earlier values and play them again, and
knows how the plant behaves. This is the position described in the FBI and CISA advisory AA26-097A, and it is what
MITRE ATT&CK for ICS calls *Manipulation of View* (T0832) and *Spoof Reporting Message* (T0856).

The attacker is not next to the gauge and is not in the camera or witness network. If that changes, see below.

## What the attacker can try

| Attack | What happens | Tested |
|---|---|---|
| Freeze the number | The needle moves away from it | yes |
| Play old values | The same | yes |
| Add, multiply or drift slowly | The difference adds up until the alarm | yes |
| Lie by less than the camera can see | **No alarm.** The size of this gap is measured in the README | yes |
| Fake the other sensors as well | The alarm still comes, because it needs only screen and needle. The name may be missing (`unclear`) or wrong | partly |
| Show the camera an old film | The alarm comes when the pressure moves, and the plant supports the screen | yes |
| Freeze the camera picture | Two equal pictures never come from a real camera: `blind` | yes |
| Cover or turn the camera | The reader is unsure: `blind` | yes |
| Show the camera a second, false gauge | **Not found** if it agrees with the false screen. Needs access to the place | no |
| Change the log afterwards | The chain of fingerprints breaks at that entry | yes |
| Rebuild the whole log | **Not found** by the chain alone. Print or send the last fingerprint to another place each day | no |
| Put instructions into the advice texts | The texts are fixed files, the model has no tools, and its answer is checked | yes |
| Flood the witness | It has no open door to the control network. `desk` listens only on this computer unless it is configured otherwise | no |

## What the witness must not become

A new way into the plant would be worse than no witness.

- `tap` can only read. The interface has no writing method.
- No service of the witness network has a route to the control network.
- Containers run without root rights, without Linux capabilities and with a read-only file system.
- Answers to incidents need a token. It is compared in constant time and is never written to the log.
- Secrets come from `.env`, which `make setup` creates and Git ignores.

## What remains

- One camera is one witness. Two cameras from two sides would also catch a false gauge.
- The gauge can fail: a blocked pipe holds the needle in place. The verdict is then `unclear` or `camera_wrong`, and
  somebody has to look.
- The connection to the simulated plant uses OPC UA without encryption. In a real plant, use *SignAndEncrypt* with
  certificates.
- Nobody outside this project has tried to break it.
