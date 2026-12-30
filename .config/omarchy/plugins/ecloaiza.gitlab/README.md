# ecloaiza.gitlab

GitLab in the Omarchy bar: running pipelines, jobs waiting for a manual start, and open merge requests from
`gitlab.home.elikesbikes.com`.

| On the bar | Meaning |
|---|---|
| icon alone | nothing running, nothing waiting for you |
| icon + number | running pipelines + waiting jobs + open merge requests |
| urgent colour | something waits for you (a blocking job or a merge request), or GitLab did not answer |
| dimmed | still loading |

- **Left click:** the card. A row opens its page in the browser. **Run** (waiting job) and **Merge** (merge request,
  only when GitLab calls it mergeable) turn into **Sure?**; click again within 4 seconds to do it. Both deploy.
- **Numbers:** a Running or Recent row starts with its pipeline number, a Waiting row with its job number, written
  as GitLab writes them (`#1234`).
- **Right click:** refresh now.
- **Recent** (last section): the 8 repos whose newest pipeline is the latest, with its branch and how it ended
  (passed, failed in the urgent colour, canceled...). Pipelines a schedule started are left out, and a repo whose
  pipeline is still running is under Running instead. Not counted on the bar. A row opens the pipeline.
- Optional jobs (jobs a pipeline does not wait for, such as the tutorials per-host deploys) are no longer listed
  since 1.1.0, so they have no Run button here; start those from the pipeline page (click the repo's Recent row).
- From a terminal: `omarchy-shell shell summon ecloaiza.gitlab ''` opens the card.

Data and actions come from `~/scripts/gitlab/gitlab-bar watch`, started once by `Service.qml` (token, refresh times,
audit lines and tests: `scripts/gitlab/README.md`). The widget refreshes in the background every 2 minutes (every
20 seconds while a pipeline runs); take it off the bar to stop that.

Install on a host: pull linux_dotfiles, `omarchy bar put ecloaiza.gitlab --section right`, then
`omarchy restart shell` (a new plugin service is not picked up by saving alone).

Colours and fonts are the Omarchy theme's, like every bar widget. Strings are in `i18n/en.json`.

| Version | Date | Change |
|---|---|---|
| 1.2.0 | 2026-12-29 | Pipeline number on Running and Recent rows, job number on Waiting rows (linux_dotfiles#89) |
| 1.1.0 | 2026-12-29 | Recent repos with pipeline status in place of Optional jobs (linux_dotfiles#86) |
| 1.0.0 | 2026-12-29 | First version (linux_dotfiles#81) |
