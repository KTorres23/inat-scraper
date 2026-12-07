import requests
import time
from typing import List, Dict, Optional, Tuple
from inat_scraper.config import INAT_API_BASE, INAT_RATE_LIMIT_DELAY, USER_AGENT
from inat_scraper.models import Observation, Contributor

class InatClient:
    def __init__(self, base_url: str = INAT_API_BASE, rate_limit_delay: float = INAT_RATE_LIMIT_DELAY):
        self.base_url = base_url
        self.rate_limit_delay = rate_limit_delay
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "application/json"
        })
        self._last_call = 0.0

    def _wait_rate_limit(self):
        elapsed = time.time() - self._last_call
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self._last_call = time.time()

    def get_observations_batch(self, obs_ids: List[int]) -> Dict[int, Tuple[Observation, Contributor]]:
        """
        Fetches a batch of observations from iNaturalist.
        Returns a dictionary mapping observation_id -> (Observation, Contributor)
        """
        if not obs_ids:
            return {}

        results = {}
        # iNat API supports up to 30 or more IDs per call
        chunk_size = 30
        for i in range(0, len(obs_ids), chunk_size):
            chunk = obs_ids[i:i + chunk_size]
            id_str = ",".join(str(cid) for cid in chunk)
            url = f"{self.base_url}/observations/{id_str}"
            
            self._wait_rate_limit()
            try:
                resp = self.session.get(url, timeout=15)
                if resp.status_code == 200:
                    data = resp.json()
                    for item in data.get("results", []):
                        oid = item.get("id")
                        user_info = item.get("user") or {}
                        username = user_info.get("login")
                        if not oid or not username:
                            continue

                        # Extract taxon details
                        taxon = item.get("taxon") or {}
                        scientific_name = taxon.get("name")
                        common_name = taxon.get("preferred_common_name")
                        iconic_taxon = taxon.get("iconic_taxon_name")

                        # Extract photo
                        photo_url = None
                        photos = item.get("photos") or []
                        if photos:
                            photo_url = photos[0].get("url")
                            # Convert square to medium or original
                            if photo_url and "square" in photo_url:
                                photo_url = photo_url.replace("square", "medium")

                        # Location & Date
                        geojson = item.get("geojson") or {}
                        coords = geojson.get("coordinates")  # [lon, lat]
                        lon = coords[0] if coords and len(coords) >= 2 else None
                        lat = coords[1] if coords and len(coords) >= 2 else None

                        obs = Observation(
                            id=oid,
                            contributor_username=username,
                            contributor_id=user_info.get("id"),
                            taxon_scientific_name=scientific_name,
                            taxon_common_name=common_name,
                            iconic_taxon_name=iconic_taxon,
                            photo_url=photo_url,
                            observed_on=item.get("observed_on"),
                            place_guess=item.get("place_guess"),
                            latitude=lat,
                            longitude=lon,
                            quality_grade=item.get("quality_grade", "research"),
                            inat_url=f"https://www.inaturalist.org/observations/{oid}"
                        )

                        contributor = Contributor(
                            id=user_info.get("id", 0),
                            username=username,
                            name=user_info.get("name"),
                            icon_url=user_info.get("icon_url"),
                            inat_url=f"https://www.inaturalist.org/people/{username}"
                        )

                        results[oid] = (obs, contributor)
                else:
                    print(f"Warning: iNat API returned {resp.status_code} for chunk {id_str}")
            except Exception as e:
                print(f"Error querying iNat API for chunk {id_str}: {e}")

        return results

    def get_user(self, username_or_id: str) -> Optional[Contributor]:
        """
        Validates and fetches user profile details from iNaturalist.
        """
        self._wait_rate_limit()
        url = f"{self.base_url}/users/{username_or_id}"
        try:
            resp = self.session.get(url, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                results = data.get("results", [])
                if results:
                    u = results[0]
                    return Contributor(
                        id=u.get("id", 0),
                        username=u.get("login"),
                        name=u.get("name"),
                        icon_url=u.get("icon_url"),
                        inat_url=f"https://www.inaturalist.org/people/{u.get('login')}"
                    )
        except Exception as e:
            print(f"Error querying iNat user '{username_or_id}': {e}")
        return None
