# mstack finder

A small, script-free plugin that helps Claude pick the right skill from [mstack](https://github.com/manjunani/mstack), a library of 227 agent
skills in 46 packs. Each mstack skill runs a Python check on your own files and ends in pass, fail, not verified
or blocked, so the verdict comes from a script rather than the model.

This plugin only recommends. The skills themselves, with their scripts, are installed from the mstack marketplace;
see the install section of the [README](https://github.com/manjunani/mstack#install). Browse every skill at https://manjunani.github.io/mstack/.

MIT licence. Generated from `skills.json` by `tools/build_directory_plugin.py`; do not edit by hand.
