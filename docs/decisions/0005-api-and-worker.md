# 0005: API, worker and tracing

Date: 29 December 2026. Status: accepted.

| Decision | Reason | What would change it |
|---|---|---|
| One application, started as four processes: API, worker, sandbox runner and web | They share one codebase and one set of types. Only the runner can reach Docker, and it has no network. The worker reads model output, so it must not hold the Docker socket | A part that needs its own release or scaling |
| No microservices, Kubernetes or Kafka | One Postgres carries the event log, the job queue and the wake-up signal for live views | More than about ten workers, or a second team |
| Live views read the event table, and Postgres `NOTIFY` only says when to look | A lost notification then costs a delay of at most 15 s, never an event | Nothing planned |
| Changing an assumption starts a new run with a link to the old one | A log that is append-only cannot go back to an earlier stage | Nothing planned |
| One job per run at a time, by a lock on the run ID | Two workers must never write to the same log | Nothing planned |
| A job whose worker is gone for 30 s is started again, and a run without a job gets one | An interrupted run must finish by itself | Nothing planned |
| The trace ID comes from the run ID | Every process adds to the same trace, also after an answer or a restart | Nothing planned |
| Requests that change something must be JSON, from the same site and at most 64 KB | There are no accounts yet, so this is what stops another site from starting runs | Sign-in, in phase 7 |

## Proven in the project workspace

- One run, two processes, one trace: Jaeger showed the API's root span, the worker and all seven stages that ran. A test covers the eighth, repair.
- The worker was stopped with `kill -9` during validation. A new worker picked the run up 35 s later, repeated only that stage and closed the line.
