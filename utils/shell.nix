# shell.nix
{ pkgs ? import <nixpkgs> {} }:

pkgs.mkShell {
  packages = [
    pkgs.python314
    pkgs.python314Packages.pip
    pkgs.python314Packages.websockets
  ];

  shellHook = ''
    exec fish
  '';
}
