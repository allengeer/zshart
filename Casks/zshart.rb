cask "zshart" do
  version "0.4.0"
  sha256 "1151728e8c9d182ea10368ad31cf71b0cc0cd16b117ce9222a66fac8ee00720e"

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
