# ecloaiza.repos

Are this computer's favourite git checkouts in sync with their server? A bar widget for tars, case and trainerroad;
each computer keeps its own list.

| On the bar | Meaning |
|---|---|
| icon, dimmed | no favourites picked yet, or still loading |
| icon alone | every favourite is in sync |
| icon + number | that many favourites need attention |
| urgent colour | at least one is behind the server, diverged, or its folder is gone |

- **Left click:** the card. Each favourite shows its branch and `↓` commits behind, `↑` commits not pushed,
  `●` uncommitted files, or "in sync". A click on a row opens a terminal in that checkout.
- **Pull:** shown on a favourite that is behind and has nothing unpushed. One click; fast-forward only, so it
  never rewrites or merges anything. A desktop notification says what happened.
- **Push (tars only):** shown on a favourite with commits to push that is not behind. Click, then **Sure?** within
  4 seconds. It is a plain `git push` of the checked-out branch: nothing is committed and none of the gacp extras
  run. A push to `main` deploys where a pipeline deploys on push.
- **Overwrite:** shown in the urgent colour on a favourite that is behind and has changed tracked files or
  unpushed commits here. Click, then **Sure?** within 4 seconds. It fetches and makes the branch match the server.
  Changed tracked files go into `git stash` first (`git stash pop` in the checkout brings them back); unpushed
  commits leave the branch (the old head is in the notification and in syslog). Untracked files stay.
- **Pick repos:** lists every git checkout under `~/devops`. Click one to star or unstar it, then **Done**.
- **Right click:** refresh now. Otherwise it refreshes every 5 minutes.
- From a terminal: `omarchy-shell shell summon ecloaiza.repos ''` opens the card.

Favourites live in `~/.config/repos-bar/favorites.json` on each computer, outside every repo. The data comes from
`~/scripts/gitlab/repos-bar watch`, started once by `Service.qml`; reading never fetches and never changes a checkout
(how it knows, limits with GitHub repos, tests: `scripts/gitlab/README.md`).

Install on a host: pull linux_dotfiles, `omarchy bar put ecloaiza.repos --section right`, then
`omarchy restart shell` (a new plugin service is not picked up by saving alone).

Colours and fonts are the Omarchy theme's, like every bar widget. Strings are in `i18n/en.json`.

| Version | Date | Change |
|---|---|---|
| 1.2.0 | 2026-12-29 | Overwrite button: pull and drop local changes (linux_dotfiles#85) |
| 1.1.0 | 2026-12-29 | Pull button; Push button on tars only (linux_dotfiles#84) |
| 1.0.0 | 2026-12-29 | First version (linux_dotfiles#82) |
