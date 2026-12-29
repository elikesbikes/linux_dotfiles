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
- **Pick repos:** lists every git checkout under `~/devops`. Click one to star or unstar it, then **Done**.
- **Right click:** refresh now. Otherwise it refreshes every 5 minutes.
- From a terminal: `omarchy-shell shell summon ecloaiza.repos ''` opens the card.

Favourites live in `~/.config/repos-bar/favorites.json` on each computer, outside every repo. The data comes from
`~/scripts/gitlab/repos-bar watch`, started once by `Service.qml`; it never fetches and never changes a checkout
(how it knows, limits with GitHub repos, tests: `scripts/gitlab/README.md`).

Install on a host: pull linux_dotfiles, `omarchy bar put ecloaiza.repos --section right`, then
`omarchy restart shell` (a new plugin service is not picked up by saving alone).

Colours and fonts are the Omarchy theme's, like every bar widget. Strings are in `i18n/en.json`.

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-29 | First version (linux_dotfiles#82) |
