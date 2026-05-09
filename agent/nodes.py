import json
import sys
import asyncio
from config.settings import logger, llm, supabase, SERPER_API_KEY, APOLLO_API_KEY
from agent.state import LeadState, EntityExtractionParams
from crawl4ai import AsyncWebCrawler
import requests

def prospector(state: LeadState):
    """Node A: Search for domains based on target niche, ignoring existing db entries."""
    logger.info(f"Prospecting for niche: {state['target_niche']}")
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": state["target_niche"], "num": state.get("num_searches", 10)})
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }
    
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        results = response.json()
    except Exception as e:
        logger.error(f"Serper API error: {e}")
        return {"company_list": []}
    
    organic_results = results.get("organic", [])
    
    # Filter domains already in Supabase
    existing_domains = []
    if supabase:
        try:
            res = supabase.table("leads").select("website").execute()
            existing_domains = [item['website'] for item in res.data]
        except Exception as e:
            logger.error(f"Error querying supabase for existing leads: {e}")
            
    company_list = []
    for r in organic_results:
        link = r.get("link", "")
        domain = link.split("/")[2] if "//" in link else link.split("/")[0]
        if domain not in existing_domains and "linkedin.com" not in domain:
            company_list.append({"name": r.get("title", domain), "url": link, "domain": domain})
            
    return {"company_list": company_list}

def process_next(state: LeadState):
    """Helper Node: pops the next company to process."""
    cl = state.get("company_list", [])
    if not cl:
        return {"current_lead": None}
    
    next_comp = cl.pop(0)
    logger.info(f"Processing next company: {next_comp['name']}")
    return {
        "company_list": cl,
        "current_lead": {
            "company_name": next_comp["name"], 
            "website": next_comp["domain"], 
            "full_url": next_comp["url"]
        },
        "executive_hierarchy": [],
        "industry": "",
        "description": "",
        "retry_count": 0,
        "status": "PENDING_REVIEW"
    }

async def async_deep_research(url: str):
    try:
        async with AsyncWebCrawler(verbose=False) as crawler:
            result = await crawler.arun(url=url)
            return result.markdown
    except Exception as e:
        logger.error(f"AsyncWebCrawler failed for {url}: {e}")
        return ""

def deep_researcher(state: LeadState):
    """Node B: Crawl4AI the website for about/team/leadership content."""
    lead = state["current_lead"]
    url = lead.get("full_url", f"https://{lead.get('website')}")
    logger.info(f"Deep crawling: {url}")
    
    try:
        # Prevent NotImplementedError on Windows for Playwright sub-processes
        if sys.platform == 'win32':
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
        markdown_content = loop.run_until_complete(async_deep_research(url))
        
        if not markdown_content or len(markdown_content) < 50:
            about_url = f"https://{lead.get('website')}/about"
            markdown_content = loop.run_until_complete(async_deep_research(about_url))
            
        lead["scraped_text"] = markdown_content[:15000] if markdown_content else ""
    except Exception as e:
        logger.error(f"Crawling failed for {url}: {e}")
        lead["scraped_text"] = ""
        
    return {"current_lead": lead}

def entity_extractor(state: LeadState):
    """Node C: Use Gemini 2.5 Flash to extract JSON."""
    logger.info("Extracting entities...")
    lead = state["current_lead"]
    text = lead.get("scraped_text", "")
    
    if not text or not llm:
        return {"retry_count": state["retry_count"] + 1}
        
    structured_llm = llm.with_structured_output(EntityExtractionParams)
    
    prompt = f"""
    Analyze the following website markdown and extract the C-Suite executives (CEO, Founder, CTO, CFO).
    Also identify the primary industry they operate in and write a short, accurate description of what the company does.
    
    Website Text:
    {text}
    """
    
    try:
        extraction = structured_llm.invoke(prompt)
        lead["company_name"] = extraction.company_name or lead["company_name"]
        
        execs = [{"name": e.name, "role": e.role, "linkedin_url": e.linkedin_url} for e in extraction.executives]
        
        target_exec = None
        for e in execs:
            if "CEO" in e["role"].upper() or "FOUNDER" in e["role"].upper():
                target_exec = e
                break
        if not target_exec and execs:
            target_exec = execs[0]
            
        if target_exec:
            lead["lead_name"] = target_exec["name"]
            lead["lead_role"] = target_exec["role"]
            lead["linkedin_url"] = target_exec.get("linkedin_url", "")
            
        return {
            "executive_hierarchy": execs,
            "industry": extraction.industry,
            "description": extraction.description,
            "current_lead": lead
        }
    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        return {"retry_count": state["retry_count"] + 1}

def linkedin_fallback(state: LeadState):
    """Fallback Node: Search LinkedIn for executives if missing."""
    lead = state["current_lead"]
    logger.info(f"Fallback search for {lead['company_name']} executives on LinkedIn")
    
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": f"site:linkedin.com/in \"{lead['company_name']}\" (CEO OR Founder OR CTO)"})
    headers = {'X-API-KEY': SERPER_API_KEY, 'Content-Type': 'application/json'}
    
    try:
        response = requests.request("POST", url, headers=headers, data=payload)
        results = response.json()
        organic = results.get("organic", [])
        if organic:
            first = organic[0]
            title = first.get("title", "")
            parts = title.split("-")
            if len(parts) >= 2:
                lead["lead_name"] = parts[0].strip()
                lead["lead_role"] = parts[1].strip()
            lead["linkedin_url"] = first.get("link", "")
    except Exception as e:
        logger.error(f"Fallback search error: {e}")
        
    return {"current_lead": lead, "retry_count": state["retry_count"] + 1}

def enrichment_tool(state: LeadState):
    """Node D: Apollo.io API to get email/phone."""
    lead = state["current_lead"]
    name = lead.get("lead_name")
    domain = lead.get("website")
    
    if name and domain and APOLLO_API_KEY:
        logger.info(f"Enriching {name} @ {domain} via Apollo")
        url = "https://api.apollo.io/v1/people/match"
        
        parts = name.split()
        first_name = parts[0] if parts else ""
        last_name = parts[-1] if len(parts) > 1 else ""
        
        payload = {
            "api_key": APOLLO_API_KEY,
            "first_name": first_name,
            "last_name": last_name,
            "domain": domain
        }
        
        try:
            res = requests.post(url, json=payload)
            data = res.json()
            person = data.get("person", {})
            if person:
                lead["email"] = person.get("email", "")
                lead["phone"] = person.get("sanitized_phone", "")
        except Exception as e:
            logger.error(f"Apollo API error: {e}")
            
    return {"current_lead": lead}

def save_to_db(state: LeadState):
    """Node E: Save extracted data to Supabase."""
    logger.info("Saving lead to database...")
    lead = state["current_lead"]
    
    if supabase:
        try:
            payload = {
                "company_name": lead.get("company_name", ""),
                "website": lead.get("website", ""),
                "lead_name": lead.get("lead_name", ""),
                "lead_role": lead.get("lead_role", ""),
                "phone": lead.get("phone", ""),
                "email": lead.get("email", ""),
                "linkedin_url": lead.get("linkedin_url", ""),
                "industry": state.get("industry", ""),
                "description": state.get("description", ""),
                "status": "PENDING_REVIEW",
                "target_niche": state["target_niche"]
            }
            supabase.table("leads").upsert(payload, on_conflict="website").execute()
            logger.info("Lead saved to Supabase (PENDING_REVIEW).")
        except Exception as e:
            logger.error(f"DB Save error: {e}")
            
    return {}

def human_approval_node(state: LeadState):
    """Dummy node where the graph interrupts before executing, waiting for Streamlit."""
    logger.info("Human Approval processed. Moving to next.")
    return {}
