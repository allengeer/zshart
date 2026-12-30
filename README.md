# Zshart

Zshart is an experimental command-not-found handler for interactive Zsh. It uses a local model through [GPU Pipeline](https://github.com/allengeer/gpupipeline) to suggest commands. Review each suggestion before running it.

## Install with Homebrew

**Release pending.** The [shared tap](https://github.com/allengeer/brews#zshart) contains the cask, but the runtime ZIP is not yet published. The commands below apply once the release is available.

```sh
brew tap allengeer/brews https://github.com/allengeer/brews.git
brew trust --cask allengeer/brews/zshart
brew install --cask allengeer/brews/zshart
```

Skip the trust command on older Homebrew versions without it. Installation does not change your shell startup files. To try the handler in a disposable shell, replace the example socket path with your service’s actual path.

```zsh
zsh -f
export ZSHART_SOCKET="/absolute/path/to/pipeline.sock"
source "$(brew --prefix)/share/zshart/zshart.zsh"
```

Exit the shell to disable the handler.

### Manage the Homebrew installation

The cask installs the Zsh client only. You supply the GPU Pipeline environment and a running V3 model. Exit any shell using the handler before upgrading or removing it.

To upgrade, run

```sh
brew update
brew upgrade --cask allengeer/brews/zshart
```

To uninstall, run `brew uninstall --cask allengeer/brews/zshart`. Keep the [shared tap](https://github.com/allengeer/brews) if you use its other casks. [View the cask definition](https://github.com/allengeer/brews/blob/main/Casks/zshart.rb).
