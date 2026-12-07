# Security policy

Please report vulnerabilities privately through [GitHub private vulnerability reporting](https://github.com/saizul/play-preflight/security/advisories/new), not in public issues. You will get a reply within 5 working days.

Supported versions: the latest release.

The tool only reads project files; it never runs Gradle or Flutter and never touches the network. XML with a `DOCTYPE` or `ENTITY` declaration is refused. Parser issues and anything that could make the tool execute project code are in scope.
