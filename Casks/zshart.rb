cask "zshart" do
  version "0.5.0"
  sha256 "22752e5630e6c73e1d60eb4e2c8d276be26241d506e523aa822d8f4f2c7fec01"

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
