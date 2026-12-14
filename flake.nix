{
  description = "Meme Games web application, optional MCP gateway, and NixOS module";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [
        "aarch64-darwin"
        "aarch64-linux"
        "x86_64-linux"
      ];
      forAllSystems = nixpkgs.lib.genAttrs systems;
      nixosModule = import ./nix/module.nix { inherit self; };
    in
    {
      packages = forAllSystems (
        system:
        let
          built = import ./nix/packages.nix {
            pkgs = nixpkgs.legacyPackages.${system};
            inherit systems;
          };
        in
        {
          default = built.meme-games;
          inherit (built)
            meme-games
            meme-games-mcp
            ;
        }
      );

      overlays.default =
        final: _prev:
        let
          built = import ./nix/packages.nix {
            pkgs = final;
            inherit systems;
          };
        in
        {
          inherit (built)
            meme-games
            meme-games-mcp
            ;
        };

      nixosModules = {
        default = nixosModule;
        meme-games = nixosModule;
      };

      devShells = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          built = import ./nix/packages.nix {
            inherit pkgs systems;
          };
        in
        {
          default = pkgs.mkShell {
            packages = [ built.devPython ];
          };
        }
      );
    };
}
