# w3id.org redirect rules

The ontology's IRIs live under `https://w3id.org/arango-solutions/`. w3id.org is a community
redirect service; its rules are maintained by pull request to
<https://github.com/perma-id/w3id.org>.

`arango-solutions/` here mirrors the directory submitted there. The redirects are live
(registered in perma-id/w3id.org#7517). To update them:

1. Fork `perma-id/w3id.org`, copy `w3id/arango-solutions/` to `ids/arango-solutions/` in the
   fork, run its checker (`node tools/check/bin/w3id-check.js ids/arango-solutions`), open a PR.
   Its rules for contributors are in `AGENTS.md` and <https://w3id.org/docs/>.
2. After it is merged, check content negotiation:
   ```bash
   curl -sI -H 'Accept: text/turtle' https://w3id.org/arango-solutions/aws-ontology
   curl -sI -H 'Accept: application/rdf+xml' https://w3id.org/arango-solutions/aws-ontology/0.6.0
   ```

To work offline, or with the files in a checkout, tools can resolve the IRIs locally: Protégé
uses `ontology/catalog-v001.xml`, and rdflib-based tools load the files directly.
