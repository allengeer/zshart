cask "zshart" do
  version "0.2.2"
  sha256 "109293a468e880113ce6cb9c11dff9a92b492a3e5cbd1f4938fb992106f1d29a"

  url "https://github.com/allengeer/zshart/releases/download/v#{version}/zshart.zip"
  name "Zshart"
  desc "Opt-in Zsh command recovery using local GPU Pipeline inference"
  homepage "https://github.com/allengeer/zshart"

  depends_on macos: :ventura
  depends_on formula: "python@3"

  artifact "zshart", target: "#{HOMEBREW_PREFIX}/share/zshart"

  binary "bin/zshart"

  postflight_steps do
    run "#{HOMEBREW_PREFIX}/bin/zshart",
        args: ["init", "--brew", "#{Dir.home}/.zshrc"],
        writable_paths: [".zshrc"], writable_base: :home,
        print_stdout: true, must_succeed: false
  end

  caveats <<~EOS
    Run zshart init if startup setup was skipped. Open a new interactive Zsh after enabling.
    Run zshart-config status to check providers. Run zshart uninit before uninstalling.
  EOS
end
