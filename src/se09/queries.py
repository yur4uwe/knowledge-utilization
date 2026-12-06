"""The same five read workloads, expressed in Cypher and SPARQL."""

ASSET_ID = "r1_Substation_Vinnytska_750kV"
PREFIX = "PREFIX se: <urn:se09:>\n"

QUERIES = {
    "Q1": (
        f"""
        MATCH (a:Asset {{id: '{ASSET_ID}'}})
        RETURN a.id AS id, a.name AS name, a.voltageKV AS voltage
        """,
        f"""
        SELECT ?id ?name ?voltage WHERE {{
            ?asset se:id "{ASSET_ID}" ; se:name ?name ; se:voltageKV ?voltage .
            BIND("{ASSET_ID}" AS ?id)
        }}
        """,
    ),
    "Q2": (
        """
        MATCH (a:Asset {category: 'Substation'})
        WHERE a.voltageKV >= 330
        RETURN a.id AS id, a.voltageKV AS voltage ORDER BY id
        """,
        """
        SELECT ?id ?voltage WHERE {
            ?asset se:category "Substation" ; se:id ?id ; se:voltageKV ?voltage .
            FILTER(?voltage >= 330)
        } ORDER BY ?id
        """,
    ),
    "Q3": (
        """
        MATCH (a:Asset {category: 'GeneratingUnit'})
        RETURN a.technology AS technology, count(*) AS units,
               sum(a.capacityMW) AS capacity ORDER BY technology
        """,
        """
        SELECT ?technology (COUNT(*) AS ?units) (SUM(?mw) AS ?capacity) WHERE {
            ?asset se:category "GeneratingUnit" ; se:technology ?technology ;
                   se:capacityMW ?mw .
        } GROUP BY ?technology ORDER BY ?technology
        """,
    ),
    "Q4": (
        f"""
        MATCH (:Asset {{id: '{ASSET_ID}'}})-[:CONNECTED_TO]->(b)
        RETURN DISTINCT b.id AS id ORDER BY id
        """,
        f"""
        SELECT DISTINCT ?id WHERE {{
            ?asset se:id "{ASSET_ID}" ; se:CONNECTED_TO ?neighbor .
            ?neighbor se:id ?id .
        }} ORDER BY ?id
        """,
    ),
    "Q5": (
        f"""
        MATCH (a:Asset {{id: '{ASSET_ID}'}})-[:CONNECTED_TO]->()-[:CONNECTED_TO]->(b)
        WHERE a.id <> b.id
        RETURN DISTINCT b.id AS id ORDER BY id
        """,
        f"""
        SELECT DISTINCT ?id WHERE {{
            ?asset se:id "{ASSET_ID}" ; se:CONNECTED_TO/se:CONNECTED_TO ?target .
            ?target se:id ?id .
            FILTER(?asset != ?target)
        }} ORDER BY ?id
        """,
    ),
}
