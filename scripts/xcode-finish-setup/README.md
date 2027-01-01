---
revision: 1
updated: 2027-01-01
---

# xcode-finish-setup

The App Store updates Xcode on kipp by itself, and afterwards iOS builds fail: the simulators are gone until
`sudo xcodebuild -runFirstLaunch` has run, and the Metal toolchain is missing (Xcode 27.2: adastra#215,
sshtars-ios#141; 27.3: cooper-ios#84, sshtars-ios#152). This job does both by itself.

| File | What |
|---|---|
| `xcode-finish-setup.sh` | the job, run as root. `--check` only reports and needs no root |
| `com.elikesbikes.xcode-finish-setup.plist` | LaunchDaemon: when Xcode's version file changes, every 15 minutes, at boot |
| `install.sh` | installs root-owned copies in `/usr/local/lib/xcode-finish-setup`; `--remove` takes everything away |
| `test_xcode_finish_setup.py` | tests against a fake Xcode |

**What it does:** nothing when all is well. Otherwise it waits 2 minutes to be sure the update is finished, skips while
an `xcodebuild` runs, checks that `xcodebuild` is signed by Apple, runs `-runFirstLaunch`, and downloads the Metal
toolchain (about 840 MB, only with 5 GB free). At most 3 tries a day per Xcode build.

**Note:** `-runFirstLaunch` also accepts Apple's Xcode licence.

**Install or update** (from a machine with this repository; asks for the kipp password):

```bash
scp -r ~/devops/github/linux_dotfiles/scripts/xcode-finish-setup kipp:
ssh -t kipp 'sudo bash ~/xcode-finish-setup/install.sh && rm -r ~/xcode-finish-setup'
```

**Log:** `/var/log/xcode-finish-setup.log` and syslog (tag `xcode-finish-setup`).
**Alert:** CheckMK service `Xcode` on kipp, from hailmary (`../checkmk-local/kipp_xcode`), independent of this job.

**Tested:** the logic with a fake Xcode (9 tests), `--check` on kipp with Xcode 27.3. **Not tested:** a real Xcode
update; the next one is the first.

| Rev | Date | Change |
|---|---|---|
| 1 | 2027-01-01 | v1.0.0 |
