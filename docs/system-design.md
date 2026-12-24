# System design

## The job

Once a second, for one gauge: read the needle, read the number on the control screen, ask what the rest of the
plant suggests, and say who is wrong if they do not fit. The operator must get the alarm within seconds. The
witness must never be able to change anything in the plant.

## Parts

```mermaid
flowchart LR
  subgraph camera[Camera network]
    cam[Camera on the gauge]
  end
  subgraph plant[Control network]
    opc[OPC UA server of the control system]
  end
  subgraph witness[Witness network]
    eye[eye<br/>reads the gauge]
    tap[tap<br/>reads the tags]
    bus[(NATS JetStream)]
    bench[bench<br/>judges]
    desk[desk<br/>log, reports, API, website]
    db[(PostgreSQL)]
    llm[Language model<br/>optional]
  end
  cam -- picture --> eye
  opc -- values, read only --> tap
  eye --> bus
  tap --> bus
  bus --> bench --> bus
  bus --> desk
  desk --> db
  desk -.-> llm
```

| Service | Work each second | Talks to |
|---|---|---|
| `eye` | one picture, seven points, one reading with its uncertainty | camera, bus |
| `tap` | all tags in one OPC UA read | control system (read only), bus |
| `bench` | plant transformer, judge, verdict | bus |
| `desk` | incidents, log, report, live page | bus, database, language model |

Each service does one thing and can be restarted alone. The simulated plant is a fifth program for demos and tests:
it plays a recording of the HAI test plant, draws the camera picture and has buttons for attacks.

## Why it is built this way

**The core knows nothing about the outside.** `domain/` holds the geometry, the judge, the log's chain and the
report rules. It has no network, no database and no neural network, so its tests run in milliseconds.
`ports.py` lists what the core needs (`Camera`, `TagSource`, `GaugeReader`, `PlantModel`, `Bus`, `Ledger`,
`Evidence`, `Writer`). `adapters/` fulfils these with ONNX Runtime, OPC UA, NATS and PostgreSQL, and the tests
fulfil them with small stand-ins. A Modbus source or another camera is one new adapter; nothing else changes.

**Reading only is part of the type.** `TagSource` has no method that writes. A programming mistake cannot send a
command to the plant, because there is nothing to call.

**The networks are apart.** `eye` sits in the camera network, `tap` in the control network, and everything with a
website or a database sits in the witness network, which has no route to the plant. In a real plant, `tap` belongs
behind a one-way data diode.

**A message can come twice or late.** Each message carries its second as a key. The bus drops repeated keys, and
`bench` ignores seconds it has already judged. A reading older than three seconds is not used. If the bus stops,
the services wait and continue where they were.

**A missing reading is a result.** No picture, an unsure network, or a picture that is bit for bit the one before
all count as "not seen". After 30 such seconds the verdict is `blind`. Silence is never shown as "all is well".

**Numbers never come from a language model.** The model only puts measured facts and official advice into
sentences. A program checks every number, every source and the tone. A text with one mistake is thrown away, and
after two tries a report from fixed rules is used. Without a language model the system works the same, with plainer
sentences.

## The judge

1. *Difference.* The needle may match any screen value of the last three seconds, because pictures arrive a little
   late. What is left is divided by the uncertainty of the reading and of the gauge.
2. *Patience.* A CUSUM adds up differences beyond one standard deviation and forgets calm ones. One bad second
   cannot raise an alarm; a small lie that stays will.
3. *Naming.* Only after an alarm does the plant transformer vote on who is wrong, and only while its value fits one
   side. It never raises an alarm by itself, because its guess is rougher than a needle.
4. *Memory.* An alarm that has named one side keeps the name, and closes after 20 calm seconds in a row.

| Verdict | Meaning |
|---|---|
| `agree` | screen and gauge fit together |
| `watch` | a small difference is adding up |
| `screen_false` | they differ, and the plant supports the gauge |
| `camera_wrong` | they differ, and the plant supports the screen |
| `unclear` | they differ, and the plant supports neither clearly |
| `blind` | no usable reading for 30 seconds |

## Growing to many gauges

One set of services watches one gauge. For more:

- `eye` and `tap` keep no state, so there can be one `eye` per camera. The subjects become `witness.gauge.<tag>`.
- `bench` keeps a minute of history per gauge. Gauges are divided among several `bench` processes by tag, and one
  tag always goes to the same process, so its seconds stay in order.
- The log takes one entry at a time. That is enough, because it receives alarms and not readings.
- Slow parts are cut off from fast ones: a report may take a minute without delaying the next verdict, and a slow
  browser loses old messages instead of making the service wait.

This has been designed, not measured. What has been measured for one gauge is in the README.

## Watching the witness

Every service offers Prometheus numbers: reading time, judging time, verdict, reports by writer, tags per second.
`backend/deploy/alerts.yml` warns when the values stop, when reading is slow, when the camera is blind, and when the screen
is false.
