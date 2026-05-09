-- Enable the pgvector extension to work with embeddings
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Create the `leads` table to store scraped and enriched lead information
CREATE TABLE IF NOT EXISTS leads (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    company_name TEXT NOT NULL,
    website TEXT UNIQUE NOT NULL,
    lead_name TEXT,
    lead_role TEXT,
    phone TEXT,
    email TEXT,
    linkedin_url TEXT,
    industry TEXT,
    description TEXT,
    status TEXT DEFAULT 'PENDING_REVIEW',
    target_niche TEXT,
    retry_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Create the `case_studies` table to store internal success stories for RAG
CREATE TABLE IF NOT EXISTS case_studies (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title TEXT NOT NULL,
    client_industry TEXT,
    challenge TEXT,
    solution TEXT,
    results TEXT,
    -- Store vector embeddings (Gemini text-embedding-004 produces 768 dimensions)
    embedding vector(768),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Create a function to similarity-search case studies
-- This function can be called via the Supabase RPC client
CREATE OR REPLACE FUNCTION match_case_studies (
    query_embedding vector(768),
    match_threshold float,
    match_count int
)
RETURNS TABLE (
    id UUID,
    title TEXT,
    challenge TEXT,
    solution TEXT,
    results TEXT,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        case_studies.id,
        case_studies.title,
        case_studies.challenge,
        case_studies.solution,
        case_studies.results,
        1 - (case_studies.embedding <=> query_embedding) AS similarity
    FROM case_studies
    WHERE 1 - (case_studies.embedding <=> query_embedding) > match_threshold
    ORDER BY case_studies.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;
