# Remaining acceptance limits

| Area | Evidence still required | How to verify |
|---|---|---|
| Peak capacity | The 80-connection profile lost requests at 500 clients. With 400 connections, all 500 received responses but p95 reached 11.54 seconds at 10,000 records. Two 1,000-client trials lost requests. | Use a dedicated staging database and independent load host, measure connection acceptance and worker/SQL timings, resolve saturation, then advance gradually. |
| External validity | Independent labelled incidents, household identity and language-pair ground truth are unavailable. | Have authorized reviewers label a de-identified independent cohort, split by incident and time, then compare class recall and duplicate review errors. |
| Accessible field use | Automated tests cover viewport widths, focus navigation, filter labels and map legend contrast. Direct participation of screen-reader users and injured users remains outstanding. | On a fictional incident, navigate the public page and voice form with NVDA or VoiceOver, submit without a keyboard, and verify the spoken receipt and error state. |
| Physical devices | Chromium emulation and a generated WAV cannot validate device microphones, power loss or Safari storage eviction. | On a prepared iPhone and Android phone, record, close the browser offline, reopen and retry online. Confirm exactly one received report and audible playback. |
| Deployment | Single-process throttling resets at restart. Shared proxy controls, TLS, backups, failover and sustained traffic depend on hosting. | Use the deployment guide on a separate staging host. Restore a fictional backup into an empty database, verify counts and tracking, and check edge policy and recovery time. |
| Dependency | Pillow advisory remains open. Flask-Login's remember-cookie path emits an upstream utcnow deprecation warning. | Recheck new releases in an isolated environment and rerun the image and session tests before rollout. |

Only explicit human duplicate confirmation removes the newer report. The TF-IDF detector can flag separate households and can miss translations. Request priority and the independently verified impact assessment measure different things. Documented QA does not certify the platform for official emergency dispatch.
