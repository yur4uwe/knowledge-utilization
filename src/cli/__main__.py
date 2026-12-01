"""
CLI entry point for Domain Knowledge Hub.
Usage:
    python -m src.cli <command> [args]
"""

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Domain Knowledge Hub CLI: manage graph, retrieval, and evaluation tasks."
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Graph commands
    subparsers.add_parser("generate-graph", help="Generate graph nodes.csv and relationships.csv")
    subparsers.add_parser("import-graph", help="Apply constraints and import CSV data into Neo4j")
    subparsers.add_parser("run-queries", help="Execute analytical Cypher queries against Neo4j")
    subparsers.add_parser("run-gds", help="Run Neo4j Graph Data Science algorithms (PageRank, Louvain)")
    subparsers.add_parser("verify-graph", help="Check Neo4j graph connectivity and constraints")

    # Retrieval commands
    subparsers.add_parser("build-corpus", help="Build and normalize data/corpus.jsonl from data/kb/*.md")
    subparsers.add_parser("chunking", help="Benchmark chunking strategies")
    subparsers.add_parser("index", help="Benchmark FAISS vector indexing and tombstone deletion")
    subparsers.add_parser("hybrid", help="Run hybrid search (BM25 + Dense RRF) verification")
    subparsers.add_parser("populate-kb", help="Populate data/kb/ directory from markdown templates")

    # Evaluation & RAG commands
    subparsers.add_parser("evaluate-gold", help="Evaluate retrieval against gold standard queries")
    subparsers.add_parser("evaluate-rag", help="Run comprehensive RAG evaluation suite")
    subparsers.add_parser("compare-graph-text", help="Run comparative benchmark: text-only vs text + graph")
    subparsers.add_parser("rag-demo", help="Run 5-query interactive RAG pipeline demo")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "generate-graph":
        from src.graph.generate_data import build_dataset
        build_dataset()
    elif args.command == "import-graph":
        from src.graph.run_import import main as import_main
        import_main()
    elif args.command == "run-queries":
        from src.graph.run_queries import main as queries_main
        queries_main()
    elif args.command == "run-gds":
        from src.graph.run_gds import main as gds_main
        gds_main()
    elif args.command == "verify-graph":
        from src.graph.verify_graph import main as verify_main
        verify_main()
    elif args.command == "build-corpus":
        from pathlib import Path
        from src.retrieval.corpus import build_corpus_and_chunks
        build_corpus_and_chunks(Path("data/kb"), Path("data/corpus.jsonl"))
    elif args.command == "chunking":
        from src.retrieval.chunking import evaluate_chunking_strategies
        evaluate_chunking_strategies()
    elif args.command == "index":
        from src.retrieval.index import evaluate_models_on_corpus
        evaluate_models_on_corpus()
    elif args.command == "hybrid":
        from src.retrieval.hybrid import run_hybrid_experiments
        run_hybrid_experiments()
    elif args.command == "populate-kb":
        from pathlib import Path
        from src.retrieval.populate_kb import generate_kb_files
        generate_kb_files(Path("data/kb"))
    elif args.command == "evaluate-gold":
        from src.evaluation.evaluate_gold import run_full_evaluation
        run_full_evaluation()
    elif args.command == "evaluate-rag":
        from src.evaluation.evaluate_rag import run_full_evaluation_pipeline
        run_full_evaluation_pipeline()
    elif args.command == "compare-graph-text":
        from src.evaluation.compare_graph_text import run_comparative_experiment
        run_comparative_experiment()
    elif args.command == "rag-demo":
        from src.rag.demo import run_pipeline_demo
        run_pipeline_demo()
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
