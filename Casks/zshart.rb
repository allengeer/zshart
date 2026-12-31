cask "zshart" do
  version "0.6.0"
  sha256 "637b5d6f9f8c32a2638b57234ae0cc3b617195bc4f648bce882e8649443484c4"

  url "https://github.com/cogforce/zshart/releases/download/v#{version}/zshart.zip"
  name "Zshart"
  desc "Opt-in Zsh command recovery using local GPU Pipeline inference"
  homepage "https://github.com/cogforce/zshart"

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
