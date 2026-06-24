"""
Circuit AI — Browser-Use Integration Service

AI-powered web automation for:
1. Component search & price comparison (Digikey, Mouser, LCSC, Octopart)
2. Datasheet download & extraction
3. Stock availability checking
4. Reference design discovery
5. BOM cost optimization

Uses browser-use (https://github.com/browser-use/browser-use) for AI browser automation.
"""

import os
import json
import re
import asyncio
import logging
from typing import Optional
from dataclasses import dataclass, field, asdict
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ─── Check if browser-use is available ───
# ─── Check if browser-use is available ───
# Lazy import — only import when actually needed (avoids slow startup)
BROWSER_USE_AVAILABLE = False
_browser_use_imported = False

def _ensure_browser_use():
    """Lazily import browser-use only when needed."""
    global BROWSER_USE_AVAILABLE, _browser_use_imported
    if _browser_use_imported:
        return BROWSER_USE_AVAILABLE
    global Agent, BrowserProfile
    _browser_use_imported = True
    try:
        from browser_use import Agent, BrowserProfile
        BROWSER_USE_AVAILABLE = True
        logger.info("browser-use loaded successfully")
    except ImportError:
        logger.warning("browser-use not installed. Browser automation features disabled.")
    except Exception as e:
        logger.warning(f"browser-use import error: {e}. Browser automation features disabled.")
    return BROWSER_USE_AVAILABLE


# ─── Data Models ───

@dataclass
class ComponentPrice:
    supplier: str
    part_number: str
    description: str
    price_usd: float
    currency: str = "USD"
    stock: int = 0
    moq: int = 1  # Minimum order quantity
    url: str = ""
    image_url: str = ""
    datasheet_url: str = ""
    manufacturer: str = ""
    package: str = ""
    category: str = ""


@dataclass
class DatasheetInfo:
    part_number: str
    manufacturer: str
    description: str
    datasheet_url: str = ""
    key_specs: dict = field(default_factory=dict)
    pinout: dict = field(default_factory=dict)
    features: list = field(default_factory=list)
    applications: list = field(default_factory=list)
    package_options: list = field(default_factory=list)
    raw_summary: str = ""


@dataclass
class SearchResult:
    query: str
    results: list = field(default_factory=list)
    total_found: int = 0
    source: str = ""
    error: str = ""


# ─── LLM Configuration ───

def get_llm():
    """Get LLM instance for browser-use agent."""
    if not _ensure_browser_use():
        return None
    
    api_key = os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    model = os.getenv("OPENROUTER_MODEL", "openrouter/auto")
    
    if not api_key or api_key == "sk-no-key":
        logger.warning("No OpenRouter API key configured. Browser-use will not work.")
        return None
    
    try:
        from browser_use.llm import ChatOpenAI
        llm = ChatOpenAI(
            model=model,
            api_key=api_key,
            base_url=base_url,
            timeout=int(os.getenv("LLM_TIMEOUT", "60")),
        )
        return llm
    except Exception as e:
        logger.error(f"Failed to create LLM: {e}")
        return None


def get_browser_profile(headless: bool = True) -> Optional[object]:
    """Get browser profile for browser-use agent."""
    if not _ensure_browser_use():
        return None
    
    try:
        from browser_use import BrowserProfile
        allowed_domains_str = os.getenv("BROWSER_USE_ALLOWED_DOMAINS", "")
        allowed_domains = [d.strip() for d in allowed_domains_str.split(",") if d.strip()] if allowed_domains_str else None
        
        profile = BrowserProfile(
            headless=headless,
            allowed_domains=allowed_domains,
        )
        return profile
    except Exception as e:
        logger.error(f"Failed to create browser profile: {e}")
        return None


# ─── Browser-Use Service ───

class BrowserUseService:
    """AI-powered browser automation service for Circuit AI."""
    
    def __init__(self):
        _ensure_browser_use()  # Make sure BROWSER_USE_AVAILABLE is set before checking
        self.enabled = BROWSER_USE_AVAILABLE and os.getenv("BROWSER_USE_ENABLED", "true").lower() == "true"
        self.llm = get_llm()
        self.headless = os.getenv("BROWSER_USE_HEADLESS", "true").lower() == "true"
    
    @property
    def is_ready(self) -> bool:
        """Check if browser-use service is ready."""
        return self.enabled and self.llm is not None
    
    async def search_component(self, query: str, supplier: str = "octopart") -> SearchResult:
        """Search for a component across suppliers using AI browser automation."""
        if not self.is_ready:
            return self._fallback_search(query, supplier)
        
        try:
            if supplier == "octopart":
                return await self._search_octopart(query)
            elif supplier == "digikey":
                return await self._search_digikey(query)
            elif supplier == "mouser":
                return await self._search_mouser(query)
            elif supplier == "lcsc":
                return await self._search_lcsc(query)
            else:
                return await self._search_octopart(query)
        except Exception as e:
            logger.error(f"Browser search error: {e}")
            return self._fallback_search(query, supplier)
    
    async def _search_octopart(self, query: str) -> SearchResult:
        """Search Octopart for components."""
        task = f"""
        Go to https://octopart.com/search?q={query}
        Wait for the search results to load.
        Extract the top 5 component results including:
        - Part number
        - Manufacturer
        - Description
        - Price (if shown)
        - Stock availability
        - Datasheet URL
        Return the data as a JSON list.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return SearchResult(
                    query=query,
                    results=self._parse_search_results(result),
                    source="octopart",
                )
        except asyncio.TimeoutError:
            logger.warning(f"Octopart search timed out for: {query}")
        except Exception as e:
            logger.error(f"Octopart search error: {e}")
        
        return self._fallback_search(query, "octopart")
    
    async def _search_digikey(self, query: str) -> SearchResult:
        """Search Digikey for components."""
        task = f"""
        Go to https://www.digikey.com/en/products/results?k={query}
        Wait for search results to load.
        Extract the top 5 results including:
        - Digikey part number
        - Manufacturer part number
        - Description
        - Price (USD)
        - Stock quantity
        - Datasheet URL
        Return as JSON list.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return SearchResult(
                    query=query,
                    results=self._parse_search_results(result),
                    source="digikey",
                )
        except asyncio.TimeoutError:
            logger.warning(f"Digikey search timed out for: {query}")
        except Exception as e:
            logger.error(f"Digikey search error: {e}")
        
        return self._fallback_search(query, "digikey")
    
    async def _search_mouser(self, query: str) -> SearchResult:
        """Search Mouser for components."""
        task = f"""
        Go to https://www.mouser.com/c/?q={query}
        Wait for search results to load.
        Extract the top 5 results including:
        - Mouser part number
        - Manufacturer part number
        - Description
        - Price (USD)
        - Stock quantity
        Return as JSON list.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return SearchResult(
                    query=query,
                    results=self._parse_search_results(result),
                    source="mouser",
                )
        except asyncio.TimeoutError:
            logger.warning(f"Mouser search timed out for: {query}")
        except Exception as e:
            logger.error(f"Mouser search error: {e}")
        
        return self._fallback_search(query, "mouser")
    
    async def _search_lcsc(self, query: str) -> SearchResult:
        """Search LCSC for components."""
        task = f"""
        Go to https://www.lcsc.com/search?q={query}
        Wait for search results to load.
        Extract the top 5 results including:
        - LCSC part number
        - Manufacturer part number
        - Description
        - Price (USD)
        - Stock quantity
        Return as JSON list.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return SearchResult(
                    query=query,
                    results=self._parse_search_results(result),
                    source="lcsc",
                )
        except asyncio.TimeoutError:
            logger.warning(f"LCSC search timed out for: {query}")
        except Exception as e:
            logger.error(f"LCSC search error: {e}")
        
        return self._fallback_search(query, "lcsc")
    
    async def get_datasheet(self, part_number: str, manufacturer: str = "") -> DatasheetInfo:
        """Get datasheet information for a component using AI browser automation."""
        if not self.is_ready:
            return self._fallback_datasheet(part_number, manufacturer)
        
        task = f"""
        Search for the datasheet of {part_number} {manufacturer} on Google.
        Go to the first datasheet result (usually from alldatasheet.com or manufacturer website).
        Extract:
        - Full description
        - Key specifications (voltage, current, frequency, etc.)
        - Pinout information
        - Features list
        - Applications
        - Package options
        Return as structured JSON.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=90)
            result = history.final_result()
            
            if result:
                return self._parse_datasheet(result, part_number, manufacturer)
        except asyncio.TimeoutError:
            logger.warning(f"Datasheet search timed out for: {part_number}")
        except Exception as e:
            logger.error(f"Datasheet search error: {e}")
        
        return self._fallback_datasheet(part_number, manufacturer)
    
    async def compare_prices(self, part_number: str) -> list:
        """Compare prices across multiple suppliers."""
        if not self.is_ready:
            return self._fallback_prices(part_number)
        
        results = []
        
        # Search all suppliers concurrently
        tasks = [
            self._get_price_from_supplier(part_number, "octopart"),
            self._get_price_from_supplier(part_number, "digikey"),
            self._get_price_from_supplier(part_number, "mouser"),
            self._get_price_from_supplier(part_number, "lcsc"),
        ]
        
        price_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for r in price_results:
            if isinstance(r, ComponentPrice):
                results.append(r)
            elif isinstance(r, Exception):
                logger.warning(f"Price comparison error: {r}")
        
        # Sort by price
        results.sort(key=lambda x: x.price_usd if x.price_usd > 0 else float('inf'))
        return results
    
    async def _get_price_from_supplier(self, part_number: str, supplier: str) -> Optional[ComponentPrice]:
        """Get price from a specific supplier."""
        task = f"""
        Go to {self._get_supplier_url(supplier, part_number)}
        Wait for the page to load.
        Extract:
        - Price in USD
        - Stock quantity
        - Minimum order quantity
        - Part description
        - Datasheet URL
        Return as JSON.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=45)
            result = history.final_result()
            
            if result:
                return self._parse_price_result(result, part_number, supplier)
        except Exception as e:
            logger.warning(f"Price fetch error from {supplier}: {e}")
        
        return None
    
    async def check_stock(self, part_number: str) -> dict:
        """Check stock availability across suppliers."""
        if not self.is_ready:
            return self._fallback_stock(part_number)
        
        task = f"""
        Go to https://octopart.com/search?q={part_number}
        Wait for results.
        Extract stock availability from:
        - Digikey stock
        - Mouser stock
        - LCSC stock
        - Arrow stock
        Return as JSON with supplier name and stock quantity.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return json.loads(result) if result.startswith("{") or result.startswith("[") else {"raw": result}
        except Exception as e:
            logger.error(f"Stock check error: {e}")
        
        return self._fallback_stock(part_number)
    
    async def find_reference_designs(self, part_number: str, application: str = "") -> list:
        """Find reference designs and application notes."""
        if not self.is_ready:
            return []
        
        task = f"""
        Search Google for: "{part_number} reference design {application}"
        Find and extract:
        - Reference design titles
        - URLs
        - Brief descriptions
        - Key components used
        Return top 5 results as JSON list.
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=60)
            result = history.final_result()
            
            if result:
                return json.loads(result) if result.startswith("[") else [{"title": result}]
        except Exception as e:
            logger.error(f"Reference design search error: {e}")
        
        return []
    
    async def optimize_bom_cost(self, bom: list) -> dict:
        """Optimize BOM cost by finding cheaper alternatives."""
        if not self.is_ready:
            return self._fallback_bom_optimize(bom)
        
        bom_json = json.dumps(bom)
        task = f"""
        Given this BOM (Bill of Materials):
        {bom_json}
        
        Search Octopart for each component and find:
        1. Cheaper alternatives with same specs
        2. Best price across suppliers
        3. Total BOM cost optimization
        
        Return JSON with:
        - original_total_cost
        - optimized_total_cost
        - savings
        - suggestions (list of component swaps)
        """
        
        try:
            agent = Agent(
                task=task,
                llm=self.llm,
                browser_profile=get_browser_profile(self.headless),
            )
            history = await asyncio.wait_for(agent.run(), timeout=120)
            result = history.final_result()
            
            if result:
                return json.loads(result) if result.startswith("{") else {"suggestions": result}
        except Exception as e:
            logger.error(f"BOM optimization error: {e}")
        
        return self._fallback_bom_optimize(bom)
    
    # ─── Helper Methods ───
    
    def _get_supplier_url(self, supplier: str, part_number: str) -> str:
        """Get supplier search URL."""
        urls = {
            "octopart": f"https://octopart.com/search?q={part_number}",
            "digikey": f"https://www.digikey.com/en/products/results?k={part_number}",
            "mouser": f"https://www.mouser.com/c/?q={part_number}",
            "lcsc": f"https://www.lcsc.com/search?q={part_number}",
        }
        return urls.get(supplier, urls["octopart"])
    
    def _parse_search_results(self, raw: str) -> list:
        """Parse search results from agent output."""
        try:
            # Try to extract JSON from the output
            json_match = re.search(r'\[.*\]', raw, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            
            # Try to find JSON object
            json_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return data.get("results", [data])
            
            return [{"raw": raw}]
        except Exception:
            return [{"raw": raw}]
    
    def _parse_datasheet(self, raw: str, part_number: str, manufacturer: str) -> DatasheetInfo:
        """Parse datasheet info from agent output."""
        try:
            json_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return DatasheetInfo(
                    part_number=part_number,
                    manufacturer=manufacturer,
                    description=data.get("description", ""),
                    datasheet_url=data.get("datasheet_url", ""),
                    key_specs=data.get("key_specs", {}),
                    pinout=data.get("pinout", {}),
                    features=data.get("features", []),
                    applications=data.get("applications", []),
                    package_options=data.get("package_options", []),
                    raw_summary=raw[:500],
                )
        except Exception:
            pass
        
        return DatasheetInfo(
            part_number=part_number,
            manufacturer=manufacturer,
            description=raw[:200],
            raw_summary=raw[:500],
        )
    
    def _parse_price_result(self, raw: str, part_number: str, supplier: str) -> Optional[ComponentPrice]:
        """Parse price result from agent output."""
        try:
            json_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return ComponentPrice(
                    supplier=supplier,
                    part_number=part_number,
                    description=data.get("description", ""),
                    price_usd=float(data.get("price", 0) or 0),
                    stock=int(data.get("stock", 0) or 0),
                    moq=int(data.get("moq", 1) or 1),
                    datasheet_url=data.get("datasheet_url", ""),
                )
        except Exception:
            pass
        
        return None
    
    # ─── Fallback Methods (when browser-use is not available) ───
    
    def _fallback_search(self, query: str, supplier: str) -> SearchResult:
        """Fallback search using local component database."""
        from app.services.component_search import ComponentSearchEngine
        results = ComponentSearchEngine.search(query)
        return SearchResult(
            query=query,
            results=results,
            total_found=len(results),
            source="local_db",
            error="browser-use not available — using local database",
        )
    
    def _fallback_datasheet(self, part_number: str, manufacturer: str) -> DatasheetInfo:
        """Fallback datasheet from local database."""
        return DatasheetInfo(
            part_number=part_number,
            manufacturer=manufacturer,
            description=f"Datasheet for {part_number} (browser-use not available for live fetch)",
            raw_summary="browser-use not available",
        )
    
    def _fallback_prices(self, part_number: str) -> list:
        """Fallback prices from local database."""
        from app.services.component_search import ComponentSearchEngine
        results = ComponentSearchEngine.search(part_number)
        return [
            ComponentPrice(
                supplier="local_db",
                part_number=r.get("part", part_number),
                description=r.get("desc", ""),
                price_usd=r.get("price", 0),
                package=r.get("package", ""),
                category=r.get("category", ""),
            )
            for r in results
        ]
    
    def _fallback_stock(self, part_number: str) -> dict:
        """Fallback stock check."""
        return {
            "part_number": part_number,
            "stock": {},
            "error": "browser-use not available for live stock check",
        }
    
    def _fallback_bom_optimize(self, bom: list) -> dict:
        """Fallback BOM optimization."""
        return {
            "original_total_cost": 0,
            "optimized_total_cost": 0,
            "savings": 0,
            "suggestions": [],
            "error": "browser-use not available for live price optimization",
        }


# ─── Singleton Instance ───

browser_service = BrowserUseService()
