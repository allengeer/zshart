cask "zshart" do
  version "0.2.4"
  sha256 "95a3d4b521ef1c80dd3819d4aa2db7a6d25b612f4b4971a05286edc1827401aa"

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
