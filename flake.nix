{
  description = "Development shell for local coding-agent benchmarks";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forEachSystem = nixpkgs.lib.genAttrs systems;
    in {
      devShells = forEachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
          python = pkgs.python312.withPackages (ps: with ps; [
            flask jinja2 psutil pytest pyyaml setuptools sqlalchemy
          ]);
        in {
          default = pkgs.mkShellNoCC {
            packages = with pkgs; [ python ruff shellcheck hadolint rsync util-linux git uv powershell ];
            shellHook = ''
              export PYTHONPATH="$PWD/src''${PYTHONPATH:+:$PYTHONPATH}"
              ai-bench() { python -m ai_bench.cli "$@"; }
            '';
          };
        });
    };
}
