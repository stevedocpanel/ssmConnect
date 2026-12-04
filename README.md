# DPCONN downloads and release automation

Download packaged macOS and Windows applications from Releases. In DPCONN, open Help → Software updates to check for updates, choose a channel, or install a retained version. Prod is the stable channel; dev and UAT are for testing.

This repository also contains release automation for publishing verified packages to dev, promoting identical packages to UAT and then prod, and retaining the latest three releases per channel. Maintainers can promote a tested version through Actions → Promote DPCONN release.

Application development, build tools, and private configuration remain in the private development repository. No AWS credentials or private SSH keys are stored here.
