# Payload analyzer: upstream services and database data

Given a Spring Boot service (T5) and the other service repositories around it, this tool works out,
for **every endpoint** of T5:

1. **The upstream service**: which other service calls this endpoint (one level up only), found by
   locating the Feign client that points at it.
2. **The payload data from upstream**: every field of the request (body fields, path variables, query
   parameters, headers), and where the upstream gets each one: its own database, the UI, a header,
   its config, or a calculation.
3. **The data T5 pulls from its own database**: which tables are looked up and by which field (the row
   must exist), which columns are compared with which fields, which columns decide a branch, and what
   gets written.

It also reports config values and downstream calls that affect the endpoint, and fields the endpoint
accepts but never uses.

It reads source code only. It doesn't compile, run or connect to anything.

## Quick start

```bash
pip install -r requirements.txt

# Analyze order-service; every sibling folder with a pom.xml/build.gradle is scanned for upstream callers
python -m analyzer --target ../mock-setup/order-service --out analysis-output

# Or list the other repositories explicitly
python -m analyzer --target path/to/t5 --services path/to/t4-a path/to/t4-b --out analysis-output
```

Output: `analysis-output/<service>-analysis.md` (readable report) and `<service>-analysis.json`
(the same data for the next steps: flow detection and payload generation).
`example-output/` has the report for the mock setup.

Run the checks against the mock setup's answer key:

```bash
python -m pytest -q
```

## How it works

| Step | File | What it does |
|---|---|---|
| Parse | `analyzer/java_model.py` | Reads every `.java` file with tree-sitter into classes, fields, methods and annotations |
| Spring model | `analyzer/spring_model.py` | Finds endpoints (`@RestController` + mappings), Feign clients, JPA entities with table/column names, Spring Data repositories and `application.yml` / `.properties` |
| Trace | `analyzer/tracer.py` | Starts at a controller method and follows the code into services, helpers and entity methods. Every value carries its origin: a request field, a database column, a config key or a downstream response. Records lookups, comparisons, branch conditions, stores and writes |
| Upstream | `analyzer/analyze.py` | Finds Feign clients in other repos whose service name and path match a T5 endpoint, traces the upstream endpoint that makes the call, and maps each argument onto T5's fields |
| Report | `analyzer/report.py` | Writes the Markdown report around the three tasks |

## What it understands

- Records and classic DTO classes with getters; nested DTOs and lists (`items[].quantity`)
- `@RequestBody`, `@PathVariable`, `@RequestParam`, `@RequestHeader`
- Spring Data `findById`, `existsById`, derived queries such as `findBySkuAndWarehouse`, `save`
- JPA `@Table`, `@Column`, `@Id`, `@ManyToOne` / `@OneToMany` + `@JoinColumn`
- Entity helper methods (`customer.isActive()` reads `STATUS`; `order.belongsTo(id)` compares with `CUSTOMER_ID`)
- `Optional` chains (`findById(...).filter(...).orElseThrow(...)`), streams, lambdas, method references, loops
- Interface-typed services followed into their implementation
- `@Value` config on fields or constructor parameters
- Feign clients by `name`/`value`, with `path` or class-level `@RequestMapping`

## Known gaps

These are the cases where an AI step should take over (the "AI interprets" layer of the design):

- **Upstream calls not made through Feign** (`RestTemplate`, `WebClient`, messaging such as Kafka) aren't
  detected yet. Those endpoints show "upstream not found".
- **Custom `@Query` / native SQL** isn't parsed, so columns used only inside a query string are missed.
- **Reflection, generated code, MapStruct mappers**: values passing through them lose their origin.
- If a service has several implementations of an interface, only the first is followed.
- Values computed from many inputs (totals, discounts) are reported as "decides a branch" for every input
  that feeds them, rather than as a precise formula.
