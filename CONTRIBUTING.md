# How changes land

- Branch from an up-to-date `origin/main`, named `<type>/<topic>`; never commit to `main`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/):
  `type(scope): subject`, lower case, imperative, at most 72 characters, with the
  Co-Authored-By footer. The commit-msg hook (`make hooks`, once per clone) and CI check it.
- `make check` passes before every push, and pull requests merge with a merge commit.
