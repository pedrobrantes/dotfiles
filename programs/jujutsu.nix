{ ... }:

{
  programs.jujutsu = {
    enable = true;
    settings = {
      user = {
        name = "PedroBrantes";
        email = "58346706+PedroBrantes@users.noreply.github.com";
      };
      ui = {
        default-command = "log";
      };
    };
  };
}
