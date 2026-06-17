# The Twelve-Factor App

A methodology for building modern, scalable, maintainable software-as-a-service apps.

---

## I. Codebase

One codebase tracked in revision control, many deploys. A twelve-factor app is always tracked in a version control system. A codebase is any single repo, or any set of repos who share a root commit. There is always a one-to-one correlation between the codebase and the app. If there are multiple codebases, it's not an app — it's a distributed system. Multiple apps sharing the same code is a violation of twelve-factor. The solution is to factor shared code into libraries which can be included through the dependency manager. There is only one codebase per app, but there will be many deploys of the app. A deploy is a running instance of the app.

---

## II. Dependencies

Explicitly declare and isolate dependencies. Most programming languages offer a packaging system for distributing support libraries. A twelve-factor app never relies on implicit existence of system-wide packages. It declares all dependencies, completely and exactly, via a dependency declaration manifest. Furthermore, it uses a dependency isolation tool during execution to ensure that no implicit dependencies "leak in" from the surrounding system. In Python, these tools are Pip for declaration and Virtualenv for isolation.

---

## III. Config

Store config in the environment. An app's config is everything that is likely to vary between deploys (staging, production, developer environments, etc). This includes resource handles to the database, Memcached, and other backing services; credentials to external services such as Amazon S3 or Twitter; and per-deploy values such as the canonical hostname for the deploy. Apps sometimes store config as constants in the code. This is a violation of twelve-factor, which requires strict separation of config from code. Config varies substantially across deploys, code does not. The twelve-factor app stores config in environment variables.

---

## IV. Backing Services

Treat backing services as attached resources. A backing service is any service the app consumes over the network as part of its normal operation. Examples include datastores (such as MySQL or CouchDB), messaging/queueing systems (such as RabbitMQ or Beanstalkd), SMTP services for outbound email (such as Postfix), and caching systems (such as Memcached). Backing services like the database are traditionally managed by the same systems administrators who deploy the app's runtime. In addition to these locally-managed services, the app may also have services provided and managed by third parties. The code for a twelve-factor app makes no distinction between local and third party services. To the app, both are attached resources, accessed via a URL or other locator/credentials stored in the config.

---

## V. Build, Release, Run

Strictly separate build and run stages. A codebase is transformed into a deploy through three stages: The build stage is a transform which converts a code repo into an executable bundle known as a build. The release stage takes the build produced by the build stage and combines it with the deploy's current config. The run stage runs the app in the execution environment. The twelve-factor app uses strict separation between the build, release, and run stages. For example, it is impossible to make changes to the code at runtime, since there is no way to propagate those changes back to the build stage.

---

## VI. Processes

Execute the app as one or more stateless processes. The app is executed in the execution environment as one or more processes. Twelve-factor processes are stateless and share-nothing. Any data that needs to persist must be stored in a stateful backing service, typically a database. The memory space or filesystem of the process can be used as a brief, single-transaction cache. The twelve-factor app never assumes that anything cached in memory or on disk will be available on a future request or job. Sticky sessions are a violation of twelve-factor and should never be used or relied upon.

---

## VII. Port Binding

Export services via port binding. Web apps are sometimes executed inside a webserver container. The twelve-factor app is completely self-contained and does not rely on runtime injection of a webserver into the execution environment to create a web-facing service. The web app exports HTTP as a service by binding to a port, and listening to requests coming in on that port. In a local development environment, the developer visits a service URL like http://localhost:5000/ to access the service exported by their app.

---

## VIII. Concurrency

Scale out via the process model. Any computer program, once run, is represented by one or more processes. Web apps have taken a variety of process-execution forms. The twelve-factor app process model means that developers can architect their app to handle diverse workloads by assigning each type of work to a process type. For example, HTTP requests may be handled by a web process, and long-running background tasks handled by a worker process. This does not exclude individual processes from handling their own internal multiplexing, via threads inside the runtime VM, or the async/evented model found in tools such as EventMachine, Twisted, or Node.js.

---

## IX. Disposability

Maximize robustness with fast startup and graceful shutdown. The twelve-factor app's processes are disposable, meaning they can be started or stopped at a moment's notice. This facilitates fast elastic scaling, rapid deployment of code or config changes, and robustness of production deploys. Processes should strive to minimize startup time. Processes shut down gracefully when they receive a SIGTERM signal from the process manager. For a web process, graceful shutdown is achieved by ceasing to listen on the service port (thereby refusing any new requests), allowing any current requests to finish, and then exiting.

---

## X. Dev/Prod Parity

Keep development, staging, and production as similar as possible. Historically, there have been substantial gaps between development and production. The twelve-factor app is designed for continuous deployment by keeping the gap between development and production small. The twelve-factor developer resists the urge to use different backing services between development and production. Gaps between backing services mean that tiny incompatibilities crop up, causing code that worked and passed tests in development to fail in production.

---

## XI. Logs

Treat logs as event streams. Logs provide visibility into the behavior of a running app. A twelve-factor app never concerns itself with routing or storage of its output stream. It should not attempt to write to or manage logfiles. Instead, each running process writes its event stream, unbuffered, to stdout. In staging or production deploys, each process' stream will be captured by the execution environment, collated together with all other streams from the app, and routed to one or more final destinations for viewing and long-term archival.

---

## XII. Admin Processes

Run admin/management tasks as one-off processes. The process formation is the array of processes that are used to do the app's regular business. Separately, developers will often wish to do one-off administrative or maintenance tasks for the app, such as running database migrations, running a console, or running one-time scripts committed into the app's repo. One-off admin processes should be run in an identical environment as the regular long-running processes of the app. They run against a release, using the same codebase and config as any process run against that release.

---

## FastAPI Best Practices

FastAPI is a modern, fast web framework for building APIs with Python 3.7+ based on standard Python type hints. Key features include automatic interactive API documentation, data validation using Pydantic, async support with asyncio, and dependency injection system. For production deployments, use Uvicorn as the ASGI server. Always define response models with Pydantic for automatic validation and documentation. Use background tasks for operations that don't need to complete before returning a response. Implement proper error handling with HTTPException. Use lifespan events for startup and shutdown operations instead of deprecated on_event decorators.

---

## Vector Databases and RAG

Retrieval-Augmented Generation (RAG) combines the power of large language models with information retrieval systems. The key components are: a document store with vector embeddings, a retrieval system that finds relevant chunks using semantic similarity, and a generation model that uses retrieved context to answer questions. Qdrant is a vector database optimized for high-performance similarity search. It supports filtering, payload storage, and both in-memory and on-disk indexes. FAISS (Facebook AI Similarity Search) is a library for efficient similarity search of dense vectors. sentence-transformers provides pre-trained models for generating semantic embeddings. The all-MiniLM-L6-v2 model produces 384-dimensional embeddings and offers a good balance of speed and quality.

---

## Redis and Caching

Redis is an in-memory data structure store used as a database, cache, and message broker. For rate limiting, the token bucket algorithm works by maintaining a count of available tokens that replenish over time. Using Redis INCR and EXPIRE commands, you can implement sliding window rate limiting without Lua scripts. Upstash provides serverless Redis compatible with the standard Redis protocol. Semantic caching stores embeddings of previous queries and their responses; when a new query arrives, if its embedding is sufficiently similar to a cached query (cosine similarity > 0.92), the cached response is returned without calling the LLM.

---

## LLM APIs and Cost Tracking

OpenRouter provides a unified API for accessing 200+ language models from providers like OpenAI, Anthropic, Google, and Meta. It uses the OpenAI-compatible API format, so you just change the base_url. Cost tracking requires logging input tokens, output tokens, model name, and computing cost as input_tokens * input_price_per_token + output_tokens * output_price_per_token. Common models and pricing: meta-llama/llama-3.1-8b-instruct costs approximately $0.05/1M input tokens and $0.08/1M output tokens. google/gemini-flash-1.5 costs approximately $0.075/1M input tokens and $0.30/1M output tokens. Time to First Token (TTFT) measures the latency from request to first streamed token and is a key performance metric for streaming APIs.
