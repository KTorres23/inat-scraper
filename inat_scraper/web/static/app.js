document.addEventListener('DOMContentLoaded', () => {
    // State
    let currentTab = 'lookup';
    let currentBadgeUsername = '';

    // Elements
    const navButtons = document.querySelectorAll('.nav-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');
    const navStatsText = document.getElementById('nav-stats-text');
    const userSearchForm = document.getElementById('user-search-form');
    const usernameInput = document.getElementById('username-input');
    const contributorResults = document.getElementById('contributor-results');
    const papersGrid = document.getElementById('papers-grid');
    const paperFilterInput = document.getElementById('paper-filter-input');
    const chips = document.querySelectorAll('.chip');

    // Scanner & PR Submission Elements
    const dropzone = document.getElementById('dropzone');
    const pdfFileInput = document.getElementById('pdf-file-input');
    const suppFileInput = document.getElementById('supp-file-input');
    const selectedPdfName = document.getElementById('selected-pdf-name');
    const startScanBtn = document.getElementById('start-scan-btn');
    const submitPrBtn = document.getElementById('submit-pr-btn');
    const ghRepoInput = document.getElementById('gh-repo-input');
    const ghTokenInput = document.getElementById('gh-token-input');
    const ghDoiInput = document.getElementById('gh-doi-input');
    const prSubmitStatus = document.getElementById('pr-submit-status');
    const scanProgress = document.getElementById('scan-progress');
    const progressBarFill = document.getElementById('progress-bar-fill');
    const scanLog = document.getElementById('scan-log');
    const scanResultsBox = document.getElementById('scan-results-box');
    const paperYearFilter = document.getElementById('paper-year-filter');
    const paperStatusFilter = document.getElementById('paper-status-filter');

    // Static JSON Store Cache
    let staticDataIndex = null;
    let staticPapers = [];
    let staticContributionsBySlug = {};

    // Modal Elements
    const badgeModal = document.getElementById('badge-modal');
    const closeModal = document.getElementById('close-modal');
    const badgePreviewContainer = document.getElementById('badge-preview-container');
    const badgeMarkdownCode = document.getElementById('badge-markdown-code');
    const copyBadgeCode = document.getElementById('copy-badge-code');

    const diagModal = document.getElementById('diag-modal');
    const closeDiagModal = document.getElementById('close-diag-modal');
    const diagBackdrop = document.getElementById('diag-backdrop');
    const diagModalContent = document.getElementById('diag-modal-content');

    if (closeDiagModal) {
        closeDiagModal.addEventListener('click', () => diagModal.classList.add('hidden'));
    }
    if (diagBackdrop) {
        diagBackdrop.addEventListener('click', () => diagModal.classList.add('hidden'));
    }

    // 1. Initial Load (load static JSONs first, then enrich from API if running)
    loadStaticJsonStore().then(() => {
        fetchGlobalStats();
        loadPapers();
    });

    async function loadStaticJsonStore() {
        try {
            const idxRes = await fetch('./data/index.json');
            if (!idxRes.ok) return;
            staticDataIndex = await idxRes.json();

            const yearFiles = Object.values(staticDataIndex.year_files || {});
            const yearArrays = await Promise.all(
                yearFiles.map(async (relPath) => {
                    try {
                        const r = await fetch(`./${relPath.replace(/^\/+/, '')}`);
                        return r.ok ? await r.json() : [];
                    } catch {
                        return [];
                    }
                })
            );
            staticPapers = yearArrays.flat();

            await Promise.all(
                staticPapers.map(async (p) => {
                    if (!p.contributions_file) return;
                    try {
                        const r = await fetch(`./${p.contributions_file.replace(/^\/+/, '')}`);
                        if (r.ok) {
                            const cData = await r.json();
                            staticContributionsBySlug[p.slug || p.id] = cData;
                        }
                    } catch {
                        // ignore individual missing contribution file
                    }
                })
            );
        } catch (e) {
            console.log('Static JSON index not available yet, falling back to API.', e);
        }
    }

    // 2. Tab Navigation
    navButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;
            switchTab(tab);
        });
    });

    function switchTab(tabName) {
        currentTab = tabName;
        navButtons.forEach(b => b.classList.toggle('active', b.dataset.tab === tabName));
        tabPanes.forEach(p => p.classList.toggle('active', p.id === `tab-${tabName}`));

        if (tabName === 'papers') {
            loadPapers();
        } else if (tabName === 'diagnostics') {
            loadDiagnosticsTab();
        }
    }

    // Diagnostics Tab Elements & Handlers
    const diagPaperSelect = document.getElementById('diag-paper-select');
    const tabDiagContent = document.getElementById('tab-diag-content');

    async function loadDiagnosticsTab(selectedPaperId = null) {
        if (!diagPaperSelect || !tabDiagContent) return;
        try {
            let papers = allPapers && allPapers.length > 0 ? allPapers : staticPapers;
            if (!papers || papers.length === 0) {
                const res = await fetch('/api/papers');
                if (res.ok) papers = await res.json();
            }

            if (!papers || papers.length === 0) {
                diagPaperSelect.innerHTML = `<option value="">No papers indexed yet</option>`;
                tabDiagContent.innerHTML = `<div class="diag-container"><p style="text-align:center; color:var(--text-dim);">No papers indexed yet. Scan a paper first to view its stage trace.</p></div>`;
                return;
            }

            diagPaperSelect.innerHTML = papers.map(p => `
                <option value="${escapeHtml(p.id)}" ${p.id === selectedPaperId ? 'selected' : ''}>
                    [${p.year || 'N/A'}] ${escapeHtml(p.title.length > 60 ? p.title.slice(0, 58) + '...' : p.title)}
                </option>
            `).join('');

            const paperToLoad = selectedPaperId || (diagPaperSelect.value || papers[0].id);
            loadPaperDiagnostics(paperToLoad);
        } catch (e) {
            console.error('Error loading diagnostics tab:', e);
        }
    }

    async function fetchPaperDiagnosticsData(paperId) {
        // 1. Try local FastAPI endpoint if running
        try {
            const res = await fetch(`/api/papers/${encodeURIComponent(paperId)}`);
            if (res.ok) {
                const paper = await res.json();
                if (paper && paper.diagnostics) return paper;
            }
        } catch {
            // Static GitHub Pages mode: fall back to static diagnostics JSON below
        }

        // 2. Fallback to static data/diagnostics/<slug>.json
        const summary = (allPapers || []).find(p => p.id === paperId)
            || (staticPapers || []).find(p => p.id === paperId);
        const slug = summary?.slug || String(paperId).replace(/[^a-zA-Z0-9._-]+/g, '_').replace(/^_+|_+$/g, '');
        const diagPath = summary?.diagnostics_file || `data/diagnostics/${slug}.json`;
        const diagRes = await fetch(`./${diagPath.replace(/^\/+/, '')}`);
        if (!diagRes.ok) {
            throw new Error('Stage diagnostics JSON has not been exported for this paper yet.');
        }
        return await diagRes.json();
    }

    async function loadPaperDiagnostics(paperId) {
        if (!tabDiagContent) return;
        tabDiagContent.innerHTML = `<div class="diag-container" style="text-align:center; padding:2rem;"><p style="color:var(--primary-mint);">Loading full stage diagnostics & trace for paper...</p></div>`;
        try {
            const paper = await fetchPaperDiagnosticsData(paperId);
            tabDiagContent.innerHTML = buildDiagnosticsHtml(paper.diagnostics, paper.title, 'tab-diag');
            setupDiagTabListeners('tab-diag');
        } catch (e) {
            tabDiagContent.innerHTML = `<div class="diag-container"><p style="color:#fbbf24;">${escapeHtml(e.message)}</p></div>`;
        }
    }

    if (diagPaperSelect) {
        diagPaperSelect.addEventListener('change', (e) => {
            if (e.target.value) {
                loadPaperDiagnostics(e.target.value);
            }
        });
    }

    // 3. Global Stats
    async function fetchGlobalStats() {
        try {
            const res = await fetch('/api/stats');
            if (res.ok) {
                const data = await res.json();
                navStatsText.textContent = `${data.total_papers} Papers • ${data.total_citations} Citations Tracked`;
                return;
            }
        } catch (e) {
            // fallback to static JSON index below
        }
        if (staticDataIndex) {
            navStatsText.textContent = `${staticDataIndex.total_papers || staticPapers.length} Papers • ${staticDataIndex.total_observations || 0} Observations (JSON)`;
        } else {
            navStatsText.textContent = `Static JSON Mode`;
        }
    }

    // 4. Contributor Impact Search
    userSearchForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const username = usernameInput.value.trim().replace(/^@/, '');
        if (username) {
            lookupUser(username);
        }
    });

    chips.forEach(chip => {
        chip.addEventListener('click', () => {
            const user = chip.dataset.user;
            usernameInput.value = user;
            lookupUser(user);
        });
    });

    async function lookupUser(query) {
        const q = query.trim();
        const qLower = q.toLowerCase();
        const isNumeric = /^\d+$/.test(q);
        contributorResults.classList.remove('hidden');
        contributorResults.innerHTML = `
            <div style="text-align: center; padding: 3rem;">
                <div class="pulse-dot" style="margin: 0 auto 1rem; width: 14px; height: 14px;"></div>
                <p style="color: var(--text-muted);">Searching JSON contributions & records for <strong>${escapeHtml(q)}</strong>...</p>
            </div>
        `;

        // 1. Search static per-paper contribution JSONs by username, user ID, or observation ID
        const matchedContribs = [];
        let matchedUsername = isNumeric ? null : q;
        let matchedUserId = isNumeric ? Number(q) : null;

        Object.values(staticContributionsBySlug).forEach(paperJson => {
            (paperJson.contributions || []).forEach(c => {
                const nameMatch = c.inat_username && c.inat_username.toLowerCase() === qLower;
                const uidMatch = isNumeric && Number(c.inat_user_id) === Number(q);
                const obsMatch = isNumeric && Number(c.observation_id) === Number(q);
                if (nameMatch || uidMatch || obsMatch) {
                    if (!matchedUsername && c.inat_username) matchedUsername = c.inat_username;
                    if (!matchedUserId && c.inat_user_id) matchedUserId = c.inat_user_id;
                    matchedContribs.push({ paper: paperJson, contrib: c });
                }
            });
        });

        // 2. Try FastAPI endpoint if running for live avatars/observation thumbnails
        try {
            const apiKey = matchedUsername || q;
            const res = await fetch(`/api/contributors/${encodeURIComponent(apiKey)}`);
            if (res.ok) {
                const data = await res.json();
                if (data && ((data.citations && data.citations.length > 0) || matchedContribs.length === 0)) {
                    renderContributorProfile(data);
                    return;
                }
            }
        } catch (err) {
            // Static-only mode: render directly from JSONs below
        }

        if (matchedContribs.length > 0) {
            const uniquePaperIds = new Set(matchedContribs.map(m => m.paper.paper_id));
            const uniqueObsIds = new Set(matchedContribs.map(m => m.contrib.observation_id).filter(Boolean));
            const syntheticData = {
                id: matchedUserId,
                username: matchedUsername || q,
                name: matchedUsername ? `@${matchedUsername}` : `User #${matchedUserId}`,
                icon_url: null,
                inat_url: matchedUsername
                    ? `https://www.inaturalist.org/people/${matchedUsername}`
                    : `https://www.inaturalist.org/users/${matchedUserId}`,
                total_papers: uniquePaperIds.size,
                total_citations: matchedContribs.length,
                observations: Array.from(uniqueObsIds).map(obsId => ({
                    id: obsId,
                    scientific_name: `Observation #${obsId}`,
                    common_name: 'Verified JSON Citation',
                    iconic_taxon: 'iNaturalist',
                    photo_url: null,
                    place: 'See observation on iNaturalist',
                    observed_on: 'N/A',
                    url: `https://www.inaturalist.org/observations/${obsId}`
                })),
                citations: matchedContribs.map(m => ({
                    paper_title: m.paper.title,
                    paper_year: m.paper.year,
                    paper_authors: [],
                    paper_journal: m.paper.journal,
                    doi: m.paper.doi,
                    context_snippet: m.contrib.context_snippet,
                    citation_role: m.contrib.citation_role || 'distribution_record',
                    source: m.contrib.source || 'main_paper'
                }))
            };
            renderContributorProfile(syntheticData);
            return;
        }

        contributorResults.innerHTML = `
            <div class="search-card" style="text-align: center; padding: 3rem;">
                <h3 style="color: var(--primary-mint); margin-bottom: 0.5rem;">No Citations Found Yet for ${escapeHtml(q)}</h3>
                <p style="color: var(--text-muted); max-width: 500px; margin: 0 auto 1.5rem;">
                    No indexed paper JSON matched that iNaturalist username, user ID, or observation ID. Submit a paper PDF to index their contributions!
                </p>
                <button class="cta-button" style="margin: 0 auto;" onclick="document.querySelector('[data-tab=scanner]').click()">
                    Submit or Scan a Paper PDF
                </button>
            </div>
        `;
    }

    function renderContributorProfile(data) {
        currentBadgeUsername = data.username;
        const avatarUrl = data.icon_url || 'https://www.inaturalist.org/assets/icon-user.png';
        const displayName = data.name ? `${data.name}` : `@${data.username}`;

        let obsCardsHtml = '';
        if (data.observations && data.observations.length > 0) {
            obsCardsHtml = data.observations.map(obs => `
                <div class="obs-card">
                    <div class="obs-img-wrapper">
                        ${obs.photo_url ? `<img src="${obs.photo_url}" class="obs-img" alt="${obs.common_name || obs.scientific_name}" loading="lazy"/>` : '<div style="display:flex;height:100%;align-items:center;justify-content:center;color:#64748b;">No Photo</div>'}
                        <span class="obs-tag">${obs.iconic_taxon || 'Specimen'}</span>
                    </div>
                    <div class="obs-body">
                        <div>
                            <h4 class="obs-scientific-name">${obs.scientific_name || 'Observation #' + obs.id}</h4>
                            <div class="obs-common-name">${obs.common_name || ''}</div>
                            <div class="obs-meta">
                                <div>📍 ${obs.place || 'Coordinates recorded'}</div>
                                <div>📅 Observed: ${obs.observed_on || 'N/A'}</div>
                            </div>
                        </div>
                        <a href="${obs.url}" target="_blank" rel="noopener noreferrer" class="obs-link">
                            View on iNaturalist ↗
                        </a>
                    </div>
                </div>
            `).join('');
        } else {
            obsCardsHtml = `<p style="color: var(--text-dim); padding: 1rem;">No individual photo vouchers registered.</p>`;
        }

        let citationsHtml = '';
        if (data.citations && data.citations.length > 0) {
            citationsHtml = data.citations.map(cit => `
                <div class="paper-item">
                    <div class="paper-header">
                        <h4 class="paper-title">${cit.paper_title || 'Untitled Research Study'}</h4>
                        <span class="paper-year-pill">${cit.paper_year || 'Publication'}</span>
                    </div>
                    <div class="paper-authors">Authors: ${Array.isArray(cit.paper_authors) ? cit.paper_authors.join(', ') : (cit.paper_authors || 'Research Team')}</div>
                    <div class="paper-journal">${cit.paper_journal || 'Peer-reviewed Journal'} ${cit.doi ? `• <a href="https://doi.org/${cit.doi}" target="_blank" style="color:var(--primary-mint)">https://doi.org/${cit.doi}</a>` : ''}</div>
                    
                    <div class="citation-quote-box">
                        "${cit.context_snippet || 'Observation data utilized in scientific study.'}"
                    </div>

                    <div style="display: flex; gap: 0.5rem; align-items: center;">
                        <span class="role-badge">Role: ${cit.citation_role.replace(/_/g, ' ')}</span>
                        <span style="font-size: 0.75rem; color: var(--text-dim);">Source: ${cit.source}</span>
                    </div>
                </div>
            `).join('');
        }

        contributorResults.innerHTML = `
            <div class="profile-hero">
                <div class="profile-avatar-wrap">
                    <img src="${avatarUrl}" class="profile-avatar" alt="${data.username}"/>
                    <div>
                        <h2 class="profile-name">${displayName}</h2>
                        <a href="${data.inat_url}" target="_blank" class="profile-handle">@${data.username} on iNaturalist ↗</a>
                    </div>
                </div>

                <div class="profile-stats-row">
                    <div class="stat-box">
                        <div class="stat-number">${data.total_papers || 0}</div>
                        <div class="stat-label">Papers Powered</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-number">${(data.observations ? data.observations.length : 0)}</div>
                        <div class="stat-label">Observations Cited</div>
                    </div>
                    <button class="badge-btn" id="open-badge-btn">
                        Get Shareable Badge 🎖️
                    </button>
                </div>
            </div>

            <div class="section-subtitle">
                <span>Organisms Cited in Research</span>
                <span style="font-size: 0.9rem; color: var(--text-dim);">${data.observations ? data.observations.length : 0} specimen(s)</span>
            </div>
            <div class="obs-gallery">${obsCardsHtml}</div>

            <div class="section-subtitle">
                <span>Scientific Publications Citing This Observer</span>
                <span style="font-size: 0.9rem; color: var(--text-dim);">${data.citations ? data.citations.length : 0} citation context(s)</span>
            </div>
            <div class="citations-list">${citationsHtml}</div>
        `;

        document.getElementById('open-badge-btn').addEventListener('click', () => {
            openBadgeModal(data.username);
        });
    }

    // 5. Badge Modal
    function openBadgeModal(username) {
        badgeModal.classList.remove('hidden');
        const badgeUrl = `${window.location.origin}/api/badge/${username}.svg`;
        badgePreviewContainer.innerHTML = `<img src="${badgeUrl}" alt="Badge preview" style="max-width: 100%; height: auto;" />`;
        badgeMarkdownCode.value = `[![iNat in Science](https://inat-in-science.org/api/badge/${username}.svg)](https://www.inaturalist.org/people/${username})`;
    }

    closeModal.addEventListener('click', () => badgeModal.classList.add('hidden'));
    copyBadgeCode.addEventListener('click', () => {
        badgeMarkdownCode.select();
        document.execCommand('copy');
        copyBadgeCode.textContent = 'Copied!';
        setTimeout(() => copyBadgeCode.textContent = 'Copy', 2000);
    });

    // 6. Browse Papers (Static JSON-first with FastAPI fallback)
    let allPapers = [];
    async function loadPapers() {
        let apiPapers = [];
        try {
            const res = await fetch('/api/papers');
            if (res.ok) {
                apiPapers = await res.json();
            }
        } catch (e) {
            // static-only mode
        }

        // Merge static JSON papers with any API papers (preferring static JSON status fields)
        const byId = new Map();
        apiPapers.forEach(p => byId.set(p.id, p));
        staticPapers.forEach(p => {
            const prev = byId.get(p.id) || {};
            byId.set(p.id, { ...prev, ...p });
        });
        allPapers = Array.from(byId.values());

        populateYearFilter(allPapers);
        applyPaperFilters();
    }

    function populateYearFilter(papers) {
        if (!paperYearFilter) return;
        const current = paperYearFilter.value;
        const years = Array.from(new Set(papers.map(p => p.year).filter(Boolean))).sort((a, b) => b - a);
        paperYearFilter.innerHTML = `<option value="">All Years</option>` +
            years.map(y => `<option value="${y}" ${String(y) === current ? 'selected' : ''}>${y}</option>`).join('');
    }

    function formatStatusBadge(status) {
        const map = {
            verified: { label: '✅ Verified Contributions', bg: 'rgba(16,185,129,0.16)', color: '#34d399', border: 'rgba(16,185,129,0.4)' },
            inat_usage_only: { label: '🌿 iNat Usage Only', bg: 'rgba(59,130,246,0.15)', color: '#93c5fd', border: 'rgba(59,130,246,0.35)' },
            needs_review_supplementary: { label: '📎 Needs Review (Supplementary)', bg: 'rgba(245,158,11,0.16)', color: '#fbbf24', border: 'rgba(245,158,11,0.4)' },
            needs_doi_input: { label: '🔍 Needs DOI Input', bg: 'rgba(239,68,68,0.16)', color: '#fca5a5', border: 'rgba(239,68,68,0.4)' }
        };
        const cfg = map[status] || map.verified;
        return `<span style="display:inline-block; padding:0.2rem 0.55rem; border-radius:999px; font-size:0.72rem; font-weight:700; background:${cfg.bg}; color:${cfg.color}; border:1px solid ${cfg.border};">${cfg.label}</span>`;
    }

    function renderPapersList(papers) {
        if (!papers || papers.length === 0) {
            papersGrid.innerHTML = `
                <div style="grid-column: 1 / -1; text-align: center; padding: 4rem 1rem;">
                    <p style="color: var(--text-muted); margin-bottom: 1rem;">No matching papers found.</p>
                    <button class="cta-button" style="margin: 0 auto;" onclick="document.querySelector('[data-tab=scanner]').click()">
                        Submit or Scan a Paper PDF
                    </button>
                </div>
            `;
            return;
        }

        papersGrid.innerHTML = papers.map(p => {
            const slug = p.slug || p.id;
            const status = p.status || ((p.contributors_count || 0) > 0 ? 'verified' : 'inat_usage_only');
            const hasJsonContrib = Boolean(staticContributionsBySlug[slug]);
            return `
            <div class="paper-item">
                <div class="paper-header">
                    <h3 class="paper-title">${escapeHtml(p.title)}</h3>
                    <span class="paper-year-pill">${p.year || 'N/A'}</span>
                </div>
                <div style="margin:0.4rem 0 0.6rem 0;">${formatStatusBadge(status)}</div>
                <div class="paper-authors">By: ${Array.isArray(p.authors) ? p.authors.join(', ') : escapeHtml(p.authors || 'Unknown')}</div>
                <div class="paper-journal">${escapeHtml(p.journal || 'Academic Publication')}</div>
                
                <div style="display:flex; justify-content:space-between; align-items:center; margin-top:1rem; border-top:1px solid rgba(255,255,255,0.08); padding-top:0.75rem; flex-wrap:wrap; gap:0.5rem;">
                    <div style="font-size:0.85rem; color:var(--primary-mint);">
                        <strong>${p.contributors_count || 0}</strong> citizen scientists credited
                    </div>
                    <div style="display:flex; gap:0.5rem; align-items:center; flex-wrap:wrap;">
                        ${hasJsonContrib ? `
                            <button type="button" class="chip view-contrib-json-btn" data-slug="${escapeHtml(slug)}" style="padding:0.25rem 0.65rem; font-size:0.78rem; border-color:rgba(16,185,129,0.4); color:var(--primary-mint);">
                                👥 Contributions JSON
                            </button>
                        ` : ''}
                        <button type="button" class="chip inspect-paper-btn" data-id="${encodeURIComponent(p.id)}" style="padding:0.25rem 0.65rem; font-size:0.78rem; border-color:var(--primary-emerald); color:var(--primary-mint);">
                            🔬 Review Stages
                        </button>
                        ${p.doi ? `<a href="https://doi.org/${p.doi}" target="_blank" class="obs-link">DOI ↗</a>` : ''}
                    </div>
                </div>
            </div>
        `}).join('');

        // View per-paper JSON contributions modal
        document.querySelectorAll('.view-contrib-json-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                const slug = btn.dataset.slug;
                const data = staticContributionsBySlug[slug];
                if (!data) return;
                const rows = (data.contributions || []).map(c => `
                    <div style="background:#060d09; border:1px solid rgba(255,255,255,0.08); border-radius:8px; padding:0.75rem; margin-bottom:0.55rem;">
                        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.4rem;">
                            <div>
                                <strong style="color:var(--primary-mint);">@${escapeHtml(c.inat_username || 'unknown')}</strong>
                                <span style="font-size:0.78rem; color:var(--text-dim);"> (User ID: ${c.inat_user_id ?? 'N/A'})</span>
                            </div>
                            ${c.observation_id ? `<a href="https://www.inaturalist.org/observations/${c.observation_id}" target="_blank" class="obs-link">Obs #${c.observation_id} ↗</a>` : ''}
                        </div>
                        <div style="font-size:0.8rem; color:var(--text-muted); margin-top:0.35rem; font-style:italic;">"${escapeHtml(c.context_snippet || '')}"</div>
                    </div>
                `).join('');
                diagModalContent.innerHTML = `
                    <h2 style="font-family:var(--font-heading); font-size:1.25rem; color:var(--primary-mint); margin-bottom:0.35rem;">${escapeHtml(data.title)}</h2>
                    <p style="font-size:0.85rem; color:var(--text-dim); margin-bottom:1rem;">
                        Status: ${formatStatusBadge(data.status)} • File: <code>data/contributions/${escapeHtml(slug)}.json</code>
                    </p>
                    <div style="max-height:60vh; overflow-y:auto;">
                        ${rows || '<p style="color:var(--text-dim);">No individual citizen scientist contributions recorded for this paper.</p>'}
                    </div>
                `;
                diagModal.classList.remove('hidden');
            });
        });

        // Attach stage review click handler for each paper
        document.querySelectorAll('.inspect-paper-btn').forEach(btn => {
            btn.addEventListener('click', async (e) => {
                e.stopPropagation();
                const paperId = decodeURIComponent(btn.dataset.id);
                try {
                    btn.textContent = 'Loading...';
                    const paper = await fetchPaperDiagnosticsData(paperId);

                    diagModalContent.innerHTML = `
                        <div style="margin-bottom:1rem;">
                            <h2 style="font-family:var(--font-heading); font-size:1.35rem; color:var(--primary-mint); margin-bottom:0.3rem;">
                                ${escapeHtml(paper.title)}
                            </h2>
                            <p style="font-size:0.85rem; color:var(--text-dim);">
                                ${paper.journal || ''} ${paper.year ? '(' + paper.year + ')' : ''} ${paper.doi ? `• DOI: ${paper.doi}` : ''}
                            </p>
                        </div>
                        <div class="diag-modal-body">
                            ${buildDiagnosticsHtml(paper.diagnostics, paper.title, 'modal-diag')}
                        </div>
                    `;
                    diagModal.classList.remove('hidden');
                    setupDiagTabListeners('modal-diag');
                } catch (err) {
                    alert('Could not load diagnostics: ' + err.message);
                } finally {
                    btn.textContent = '🔬 Review Stages';
                }
            });
        });
    }

    function applyPaperFilters() {
        const query = (paperFilterInput ? paperFilterInput.value : '').toLowerCase();
        const yearVal = paperYearFilter ? paperYearFilter.value : '';
        const statusVal = paperStatusFilter ? paperStatusFilter.value : '';

        const filtered = allPapers.filter(p => {
            const matchesQuery = !query ||
                p.title.toLowerCase().includes(query) ||
                (p.doi && p.doi.toLowerCase().includes(query)) ||
                (p.journal && p.journal.toLowerCase().includes(query)) ||
                (Array.isArray(p.authors) && p.authors.some(a => a.toLowerCase().includes(query)));
            const matchesYear = !yearVal || String(p.year) === yearVal;
            const pStatus = p.status || ((p.contributors_count || 0) > 0 ? 'verified' : 'inat_usage_only');
            const matchesStatus = !statusVal || pStatus === statusVal;
            return matchesQuery && matchesYear && matchesStatus;
        });
        renderPapersList(filtered);
    }

    if (paperFilterInput) paperFilterInput.addEventListener('input', applyPaperFilters);
    if (paperYearFilter) paperYearFilter.addEventListener('change', applyPaperFilters);
    if (paperStatusFilter) paperStatusFilter.addEventListener('change', applyPaperFilters);

    // 7. PDF Scanner & GitHub PR Submission Drag & Drop
    dropzone.addEventListener('click', () => pdfFileInput.click());

    ['dragenter', 'dragover'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropzone.classList.add('dragover');
        });
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            dropzone.classList.remove('dragover');
        });
    });

    dropzone.addEventListener('drop', (e) => {
        const files = e.dataTransfer.files;
        if (files.length > 0 && files[0].name.toLowerCase().endsWith('.pdf')) {
            pdfFileInput.files = files;
            handlePdfSelected(files[0]);
        }
    });

    pdfFileInput.addEventListener('change', () => {
        if (pdfFileInput.files.length > 0) {
            handlePdfSelected(pdfFileInput.files[0]);
        }
    });

    function handlePdfSelected(file) {
        selectedPdfName.textContent = `Selected: ${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;
        startScanBtn.disabled = false;
        if (submitPrBtn) submitPrBtn.disabled = false;
    }

    function fileToBase64(file) {
        return new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
                const res = String(reader.result || '');
                resolve(res.split(',')[1] || '');
            };
            reader.onerror = reject;
            reader.readAsDataURL(file);
        });
    }

    if (submitPrBtn) {
        submitPrBtn.addEventListener('click', async () => {
            if (!pdfFileInput.files || pdfFileInput.files.length === 0) return;
            const repoFull = (ghRepoInput ? ghRepoInput.value.trim() : '');
            const token = (ghTokenInput ? ghTokenInput.value.trim() : '');
            const manualDoi = (ghDoiInput ? ghDoiInput.value.trim() : '');

            prSubmitStatus.classList.remove('hidden');

            if (!repoFull || !repoFull.includes('/')) {
                prSubmitStatus.innerHTML = `<p style="color:#fbbf24;">Please enter the target GitHub repository as <code>owner/repo</code> to create a Pull Request.</p>`;
                return;
            }
            if (!token) {
                prSubmitStatus.innerHTML = `
                    <p style="color:#fbbf24;">No GitHub Token provided for automatic API PR creation.</p>
                    <p style="font-size:0.85rem; color:var(--text-muted); margin-top:0.4rem;">
                        You can either enter a GitHub PAT with <code>repo</code> scope above, or manually upload your PDF into <code>submissions/</code> via
                        <a href="https://github.com/${encodeURIComponent(repoFull.split('/')[0])}/${encodeURIComponent(repoFull.split('/')[1])}/upload/main/submissions" target="_blank" style="color:var(--primary-mint);">GitHub Web Upload ↗</a> to open a Pull Request.
                    </p>
                `;
                return;
            }

            const pdfFile = pdfFileInput.files[0];
            const suppFile = suppFileInput.files[0] || null;
            submitPrBtn.disabled = true;
            prSubmitStatus.innerHTML = `<p style="color:var(--primary-mint);">Creating branch and uploading <strong>${escapeHtml(pdfFile.name)}</strong> to GitHub PR...</p>`;

            try {
                const [owner, repo] = repoFull.split('/');
                const headers = {
                    'Authorization': `Bearer ${token}`,
                    'Accept': 'application/vnd.github+json',
                    'Content-Type': 'application/json'
                };

                // 1. Get default branch & HEAD SHA
                const repoRes = await fetch(`https://api.github.com/repos/${owner}/${repo}`, { headers });
                if (!repoRes.ok) throw new Error('Could not access GitHub repository (check owner/repo and token).');
                const repoInfo = await repoRes.json();
                const baseBranch = repoInfo.default_branch || 'main';

                const refRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/git/ref/heads/${baseBranch}`, { headers });
                if (!refRes.ok) throw new Error(`Could not resolve base branch ${baseBranch}.`);
                const refData = await refRes.json();
                const baseSha = refData.object.sha;

                // 2. Create submission branch
                const safeStem = pdfFile.name.replace(/[^a-zA-Z0-9._-]+/g, '_');
                const branchName = `submit/${safeStem.replace(/\.pdf$/i, '')}-${Date.now()}`;
                const createRefRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/git/refs`, {
                    method: 'POST',
                    headers,
                    body: JSON.stringify({ ref: `refs/heads/${branchName}`, sha: baseSha })
                });
                if (!createRefRes.ok) throw new Error('Failed to create PR branch on GitHub.');

                // 3. Upload PDF to submissions/
                const pdfBase64 = await fileToBase64(pdfFile);
                const pdfPath = `submissions/${safeStem}`;
                const uploadPdfRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/contents/${pdfPath}`, {
                    method: 'PUT',
                    headers,
                    body: JSON.stringify({
                        message: `Submit paper PDF: ${pdfFile.name}`,
                        content: pdfBase64,
                        branch: branchName
                    })
                });
                if (!uploadPdfRes.ok) throw new Error('Failed to upload PDF to PR branch.');

                // 4. Upload optional supplementary file
                if (suppFile) {
                    const suppSafe = suppFile.name.replace(/[^a-zA-Z0-9._-]+/g, '_');
                    const suppBase64 = await fileToBase64(suppFile);
                    await fetch(`https://api.github.com/repos/${owner}/${repo}/contents/submissions/${suppSafe}`, {
                        method: 'PUT',
                        headers,
                        body: JSON.stringify({
                            message: `Add supplementary file: ${suppFile.name}`,
                            content: suppBase64,
                            branch: branchName
                        })
                    });
                }

                // 5. Open Pull Request
                const prBody = [
                    `Submitted via iNat in Science Web Portal.`,
                    `- PDF: \`${pdfPath}\``,
                    suppFile ? `- Supplementary: \`submissions/${suppFile.name}\`` : '',
                    manualDoi ? `- Submitted DOI: \`${manualDoi}\`` : '',
                    `\n> Maintainer: apply the \`evaluate\` label to run Docling + Qwen (Ollama) on the self-hosted runner.`
                ].filter(Boolean).join('\n');

                const prRes = await fetch(`https://api.github.com/repos/${owner}/${repo}/pulls`, {
                    method: 'POST',
                    headers,
                    body: JSON.stringify({
                        title: `Paper Submission: ${pdfFile.name}`,
                        head: branchName,
                        base: baseBranch,
                        body: prBody
                    })
                });
                if (!prRes.ok) throw new Error('Uploaded files, but failed to open Pull Request.');
                const prData = await prRes.json();

                prSubmitStatus.innerHTML = `
                    <div style="padding:1rem; border:1px solid rgba(16,185,129,0.4); border-radius:8px; background:rgba(16,185,129,0.08);">
                        <h4 style="color:var(--primary-mint); margin-bottom:0.4rem;">✅ Pull Request Created!</h4>
                        <p style="font-size:0.9rem; color:var(--text-main);">
                            PR #${prData.number}: <a href="${prData.html_url}" target="_blank" style="color:var(--primary-mint); font-weight:700;">${escapeHtml(prData.html_url)} ↗</a>
                        </p>
                        <p style="font-size:0.8rem; color:var(--text-dim); margin-top:0.35rem;">
                            Once a maintainer applies the <code>evaluate</code> label, the GitHub Action will evaluate the paper and post the generated JSON results.
                        </p>
                    </div>
                `;
            } catch (err) {
                prSubmitStatus.innerHTML = `<p style="color:#ef4444;">PR Submission Error: ${escapeHtml(err.message)}</p>`;
            } finally {
                submitPrBtn.disabled = false;
            }
        });
    }

    startScanBtn.addEventListener('click', async () => {
        if (!pdfFileInput.files || pdfFileInput.files.length === 0) return;

        const pdfFile = pdfFileInput.files[0];
        const suppFile = suppFileInput.files[0] || null;

        startScanBtn.disabled = true;
        scanProgress.classList.remove('hidden');
        scanResultsBox.classList.add('hidden');

        // Animated progress steps
        updateStepper(1, 'Docling converting PDF layout, tables & captions...');

        const formData = new FormData();
        formData.append('pdf', pdfFile);
        if (suppFile) {
            formData.append('supplementary', suppFile);
        }

        const stepTimer1 = setTimeout(() => updateStepper(2, 'Scanning supplementary tables & links...'), 2500);
        const stepTimer2 = setTimeout(() => updateStepper(3, 'Running Qwen 2.5 on RTX 4060 Ti for structured citation context...'), 5000);
        const stepTimer3 = setTimeout(() => updateStepper(4, 'Validating candidates against iNaturalist API v1...'), 8000);

        try {
            const res = await fetch('/api/scan', {
                method: 'POST',
                body: formData
            });

            clearTimeout(stepTimer1);
            clearTimeout(stepTimer2);
            clearTimeout(stepTimer3);

            if (!res.ok) {
                const errData = await res.json();
                throw new Error(errData.detail || 'Scan failed.');
            }

            const data = await res.json();
            progressBarFill.style.width = '100%';
            scanLog.textContent = `Scan complete! Found ${data.citations_count} citations across ${data.contributors_count} contributors.`;

            renderScanResults(data);
            fetchGlobalStats();
            loadPapers();
        } catch (err) {
            scanLog.textContent = `Error: ${err.message}`;
            scanLog.style.color = '#ef4444';
        } finally {
            startScanBtn.disabled = false;
        }
    });

    function updateStepper(step, logMsg) {
        progressBarFill.style.width = `${step * 25}%`;
        scanLog.textContent = logMsg;
        document.querySelectorAll('.stage-item').forEach((item, idx) => {
            item.classList.toggle('active', idx + 1 <= step);
        });
    }

    function renderScanResults(data) {
        scanResultsBox.classList.remove('hidden');
        scanResultsBox.innerHTML = `
            <div class="search-card" style="margin-top: 2rem;">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem; margin-bottom:0.5rem;">
                    <h3 style="color: var(--primary-mint); margin: 0;">🎉 Paper Ingestion Successful!</h3>
                    <span class="diag-badge diag-badge-ok">Processed via Docling + Qwen 2.5 + iNat Ground Truth</span>
                </div>
                <h4 style="font-family: var(--font-heading); font-size: 1.3rem;">${escapeHtml(data.paper.title)}</h4>
                <p style="color: var(--text-dim); margin-bottom: 1.5rem;">
                    ${escapeHtml(data.paper.journal || '')} ${data.paper.year ? '(' + data.paper.year + ')' : ''}
                    ${data.paper.doi ? `• DOI: <a href="https://doi.org/${data.paper.doi}" target="_blank" style="color:var(--primary-emerald)">${data.paper.doi} ↗</a>` : ''}
                </p>

                <div class="profile-stats-row" style="margin-bottom: 2rem;">
                    <div class="stat-box">
                        <div class="stat-number">${data.citations_count}</div>
                        <div class="stat-label">Citations Created</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-number">${data.contributors_count}</div>
                        <div class="stat-label">Contributors Honored</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-number">${data.observations_count}</div>
                        <div class="stat-label">Observations Linked</div>
                    </div>
                </div>

                <!-- Integrated Diagnostics Console for Human Review -->
                <div style="margin-bottom: 2rem;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:1rem;">
                        <h4 style="margin:0; font-family:var(--font-heading);">
                            🔬 Human Review & Stage Diagnostics
                        </h4>
                        <span style="font-size:0.8rem; color:var(--text-dim);">
                            Click tabs below to inspect each stage's inputs & outputs
                        </span>
                    </div>
                    ${buildDiagnosticsHtml(data.diagnostics, data.paper.title, 'scan-diag')}
                </div>

                <h4 style="margin-bottom: 1rem;">Extracted Scientific Citations:</h4>
                <div class="citations-list">
                    ${data.citations.map(c => `
                        <div class="paper-item">
                            <div style="display:flex; justify-content:space-between; margin-bottom:0.5rem;">
                                <strong style="color: var(--primary-mint)">@${escapeHtml(c.contributor_username)}</strong>
                                <span class="role-badge">${escapeHtml(c.citation_role)}</span>
                            </div>
                            <div class="citation-quote-box">"${escapeHtml(c.context_snippet)}"</div>
                            <div style="font-size:0.8rem; color:var(--text-dim);">
                                ${c.observation_id ? `Observation #${c.observation_id}` : 'Mentioned contributor'} • Source: ${escapeHtml(c.source)}
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;

        setupDiagTabListeners('scan-diag');
    }

    function buildDiagnosticsHtml(diag, paperTitle, prefix = 'diag') {
        if (!diag) {
            return `<div class="diag-container"><p style="color:var(--text-dim); text-align:center;">No stage diagnostic logs available for this paper.</p></div>`;
        }

        const s1 = diag.step_1_docling || {};
        const s2 = diag.step_2_supplementary || {};
        const s3 = diag.step_3_llm || {};
        const s4 = diag.step_4_crossref || {};
        const s5 = diag.step_5_inat_ground_truth || {};
        const s6 = diag.step_6_curated_citations || {};

        return `
            <div class="diag-container" id="${prefix}-wrap">
                <div class="diag-header-row">
                    <div class="diag-title-area">
                        <span class="diag-badge diag-badge-ok">Zero-Hallucination Audit Trace</span>
                        <span style="font-size:0.82rem; color:var(--text-muted);">${escapeHtml(paperTitle || '')}</span>
                    </div>
                </div>

                <!-- Stage Navigation Pills -->
                <div class="diag-nav" id="${prefix}-nav">
                    <button type="button" class="diag-nav-btn active" data-pane="${prefix}-s1">1. Docling Layout</button>
                    <button type="button" class="diag-nav-btn" data-pane="${prefix}-s2">2. Supplementary</button>
                    <button type="button" class="diag-nav-btn" data-pane="${prefix}-s3">3. Qwen 2.5 LLM</button>
                    <button type="button" class="diag-nav-btn" data-pane="${prefix}-s4">4. Crossref Metadata</button>
                    <button type="button" class="diag-nav-btn" data-pane="${prefix}-s5">5. iNat Ground Truth</button>
                    <button type="button" class="diag-nav-btn" data-pane="${prefix}-s6">6. Citations</button>
                </div>

                <!-- STAGE 1: Docling Layout & Text -->
                <div class="diag-stage-pane active" id="${prefix}-s1">
                    <div class="diag-metrics-grid">
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Document Pages</span>
                            <span class="diag-metric-value">${s1.page_count || 'N/A'}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Extracted Chars</span>
                            <span class="diag-metric-value">${s1.total_text_chars ? s1.total_text_chars.toLocaleString() : 'N/A'}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Tables Parsed</span>
                            <span class="diag-metric-value">${s1.tables_count ?? 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Header DOI Detected</span>
                            <span class="diag-metric-value" style="font-size:0.82rem; color:var(--primary-mint); word-break:break-all;">
                                ${s1.detected_header_doi || 'None detected'}
                            </span>
                        </div>
                    </div>

                    <div class="diag-box">
                        <div class="diag-box-title">
                            <span>First Page Header Excerpt (Ground Truth for Title & DOI)</span>
                            ${s1.detected_header_doi ? `<span class="diag-badge diag-badge-ok">Header DOI: ${s1.detected_header_doi}</span>` : ''}
                        </div>
                        <pre class="diag-code-block">${escapeHtml(s1.header_preview || 'No header text available')}</pre>
                    </div>

                    ${s1.quick_regex_observation_ids && s1.quick_regex_observation_ids.length > 0 ? `
                        <div class="diag-box">
                            <div class="diag-box-title">Regex-detected iNaturalist Observation IDs in Text:</div>
                            <div style="display:flex; gap:0.5rem; flex-wrap:wrap;">
                                ${s1.quick_regex_observation_ids.map(id => `<span class="diag-badge diag-badge-info">#${id}</span>`).join('')}
                            </div>
                        </div>
                    ` : ''}

                    ${s1.acknowledgments_found ? `
                        <div class="diag-box">
                            <div class="diag-box-title">Extracted Acknowledgments Section</div>
                            <pre class="diag-code-block">${escapeHtml(s1.acknowledgments_preview || '')}</pre>
                        </div>
                    ` : ''}
                </div>

                <!-- STAGE 2: Supplementary Material -->
                <div class="diag-stage-pane" id="${prefix}-s2">
                    <div class="diag-metrics-grid">
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Supplementary Files</span>
                            <span class="diag-metric-value">${(s2.files_parsed && s2.files_parsed.length) ? s2.files_parsed.length : 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Ext. Dataset Links</span>
                            <span class="diag-metric-value">${(s2.detected_external_links && s2.detected_external_links.length) ? s2.detected_external_links.length : 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Obs IDs in Tables</span>
                            <span class="diag-metric-value">${(s2.observations_from_supp && s2.observations_from_supp.length) ? s2.observations_from_supp.length : 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Contributors in Tables</span>
                            <span class="diag-metric-value">${(s2.contributors_from_supp && s2.contributors_from_supp.length) ? s2.contributors_from_supp.length : 0}</span>
                        </div>
                    </div>

                    <div class="diag-box">
                        <div class="diag-box-title">Detected External Repositories (Figshare, Zenodo, Dryad)</div>
                        ${s2.detected_external_links && s2.detected_external_links.length > 0 ? `
                            <ul style="padding-left:1.25rem; font-size:0.85rem; color:var(--primary-mint);">
                                ${s2.detected_external_links.map(link => `<li><a href="${link}" target="_blank" style="color:var(--primary-mint);">${link} ↗</a></li>`).join('')}
                            </ul>
                        ` : `<p style="font-size:0.85rem; color:var(--text-dim);">No external repository links found in paper text.</p>`}
                    </div>

                    ${s2.files_parsed && s2.files_parsed.length > 0 ? `
                        <div class="diag-box">
                            <div class="diag-box-title">Parsed Supplementary Files:</div>
                            <p style="font-size:0.85rem; color:var(--text-main);">${s2.files_parsed.join(', ')}</p>
                        </div>
                    ` : ''}
                </div>

                <!-- STAGE 3: Qwen 2.5 Structured Reasoning -->
                <div class="diag-stage-pane" id="${prefix}-s3">
                    <div class="diag-metrics-grid">
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">LLM Engine</span>
                            <span class="diag-metric-value" style="font-size:0.95rem;">${s3.model || 'qwen2.5:7b'}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Candidate Obs</span>
                            <span class="diag-metric-value">${s3.candidate_observations ? s3.candidate_observations.length : 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Candidate Users</span>
                            <span class="diag-metric-value">${s3.candidate_contributors ? s3.candidate_contributors.length : 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">LLM Suggested DOI</span>
                            <span class="diag-metric-value" style="font-size:0.8rem; word-break:break-all;">${s3.llm_doi || 'None'}</span>
                        </div>
                    </div>

                    <div class="diag-box">
                        <div class="diag-box-title">Raw Structured JSON from Qwen 2.5 (RTX 4060 Ti)</div>
                        <pre class="diag-code-block">${escapeHtml(JSON.stringify(s3.raw_output || {}, null, 2))}</pre>
                    </div>
                </div>

                <!-- STAGE 4: Crossref Metadata Resolution -->
                <div class="diag-stage-pane" id="${prefix}-s4">
                    <div class="diag-box">
                        <div class="diag-box-title">DOI Resolution & Priority Comparison</div>
                        <table class="diag-comparison-table">
                            <thead>
                                <tr>
                                    <th>Source</th>
                                    <th>DOI Candidate</th>
                                    <th>Priority & Status</th>
                                </tr>
                            </thead>
                            <tbody>
                                <tr>
                                    <td><strong>First Page Header Regex</strong></td>
                                    <td><code>${s4.header_doi || 'Not found'}</code></td>
                                    <td><span class="diag-badge diag-badge-ok">Ground Truth Priority</span></td>
                                </tr>
                                <tr>
                                    <td><strong>Qwen 2.5 LLM Extraction</strong></td>
                                    <td><code>${s4.llm_doi || 'Not found'}</code></td>
                                    <td><span class="diag-badge diag-badge-info">Semantic Extract</span></td>
                                </tr>
                                <tr style="background:rgba(16,185,129,0.06);">
                                    <td><strong>Selected DOI for Crossref</strong></td>
                                    <td><strong style="color:var(--primary-mint);">${s4.selected_doi || 'N/A'}</strong></td>
                                    <td><span class="diag-badge diag-badge-ok">${s4.doi_source || 'Resolved'}</span></td>
                                </tr>
                            </tbody>
                        </table>
                    </div>

                    <div class="diag-box">
                        <div class="diag-box-title">Resolved Academic Metadata (Official Publisher Record)</div>
                        <table class="diag-comparison-table">
                            <tr><th style="width:25%;">Official Title</th><td><strong>${escapeHtml(s4.title || 'Untitled')}</strong></td></tr>
                            <tr><th>Journal</th><td>${escapeHtml(s4.journal || 'N/A')}</td></tr>
                            <tr><th>Year</th><td>${s4.year || 'N/A'}</td></tr>
                            <tr><th>Authors</th><td>${Array.isArray(s4.authors) ? s4.authors.join(', ') : (s4.authors || 'N/A')}</td></tr>
                            ${s4.doi_url ? `<tr><th>Official Link</th><td><a href="${s4.doi_url}" target="_blank" style="color:var(--primary-mint);">${s4.doi_url} ↗</a></td></tr>` : ''}
                        </table>
                    </div>
                </div>

                <!-- STAGE 5: iNaturalist API Ground Truth Verification -->
                <div class="diag-stage-pane" id="${prefix}-s5">
                    <div class="diag-metrics-grid">
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Candidates Evaluated</span>
                            <span class="diag-metric-value">${s5.total_candidate_obs || 0}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Verified Observations</span>
                            <span class="diag-metric-value" style="color:var(--primary-mint);">${(s5.verified_observations ? s5.verified_observations.length : 0)}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Filtered / Hallucinated</span>
                            <span class="diag-metric-value" style="color:${(s5.rejected_observation_ids && s5.rejected_observation_ids.length > 0) ? '#f87171' : 'var(--text-dim)'};">
                                ${(s5.rejected_observation_ids ? s5.rejected_observation_ids.length : 0)}
                            </span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Verified Observers</span>
                            <span class="diag-metric-value" style="color:var(--primary-mint);">${(s5.verified_usernames ? s5.verified_usernames.length : 0)}</span>
                        </div>
                    </div>

                    <!-- Verified Observations List -->
                    <div class="diag-box">
                        <div class="diag-box-title">Verified iNaturalist Observations (Live from api.inaturalist.org)</div>
                        ${s5.verified_observations && s5.verified_observations.length > 0 ? `
                            <div>
                                ${s5.verified_observations.map(o => `
                                    <div class="diag-obs-item">
                                        <img src="${o.photo_url || ''}" class="diag-obs-thumb" onerror="this.src='data:image/svg+xml;utf8,<svg xmlns=\\'http://www.w3.org/2000/svg\\' width=\\'44\\' height=\\'44\\'><rect width=\\'44\\' height=\\'44\\' fill=\\'%23042f1f\\'/></svg>'"/>
                                        <div style="flex:1;">
                                            <div style="display:flex; justify-content:space-between; align-items:center;">
                                                <a href="https://www.inaturalist.org/observations/${o.id}" target="_blank" style="color:var(--primary-mint); font-weight:700; font-size:0.85rem;">
                                                    Observation #${o.id} ↗
                                                </a>
                                                <span class="diag-badge diag-badge-ok">${o.quality_grade || 'verified'}</span>
                                            </div>
                                            <div style="font-size:0.8rem; color:var(--text-main); font-style:italic;">
                                                ${escapeHtml(o.taxon || 'Unspecified Taxon')} ${o.common_name ? `(${escapeHtml(o.common_name)})` : ''}
                                            </div>
                                            <div style="font-size:0.75rem; color:var(--text-dim);">
                                                Observer: <strong>@${escapeHtml(o.observer || 'unknown')}</strong>
                                            </div>
                                        </div>
                                    </div>
                                `).join('')}
                            </div>
                        ` : `<p style="font-size:0.85rem; color:var(--text-dim);">No direct observation IDs verified in this paper.</p>`}
                    </div>

                    <!-- Hallucination Audit / Rejections -->
                    ${s5.rejected_observation_ids && s5.rejected_observation_ids.length > 0 ? `
                        <div class="diag-box" style="border-color:rgba(239, 68, 68, 0.4);">
                            <div class="diag-box-title" style="color:#f87171;">
                                <span>⚠️ Filtered / Hallucinated Observation IDs (Discarded)</span>
                                <span class="diag-badge diag-badge-danger">${s5.rejected_observation_ids.length} Rejected</span>
                            </div>
                            <p style="font-size:0.8rem; color:var(--text-muted); margin-bottom:0.5rem;">
                                The following candidate IDs were rejected by the iNaturalist API (HTTP 404 / non-existent) and were discarded to preserve zero-hallucination integrity:
                            </p>
                            <div style="display:flex; gap:0.5rem; flex-wrap:wrap;">
                                ${s5.rejected_observation_ids.map(id => `<span class="diag-badge diag-badge-danger">#${id} (Invalid)</span>`).join('')}
                            </div>
                        </div>
                    ` : `
                        <div class="diag-box" style="border-color:rgba(16, 185, 129, 0.2);">
                            <div style="display:flex; align-items:center; gap:0.5rem; color:var(--primary-mint); font-size:0.85rem; font-weight:600;">
                                <span>🛡️ Zero Hallucinations: All queried observation IDs were confirmed valid on iNaturalist.</span>
                            </div>
                        </div>
                    `}

                    ${s5.verified_usernames && s5.verified_usernames.length > 0 ? `
                        <div class="diag-box">
                            <div class="diag-box-title">Verified Contributor Profiles</div>
                            <div style="display:flex; gap:0.5rem; flex-wrap:wrap;">
                                ${s5.verified_usernames.map(u => `
                                    <a href="https://www.inaturalist.org/people/${u}" target="_blank" class="diag-badge diag-badge-ok" style="text-decoration:none;">
                                        @${u} ↗
                                    </a>
                                `).join('')}
                            </div>
                        </div>
                    ` : ''}
                </div>

                <!-- STAGE 6: Curated Database Citations -->
                <div class="diag-stage-pane" id="${prefix}-s6">
                    <div class="diag-metrics-grid">
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Citations Created</span>
                            <span class="diag-metric-value" style="color:var(--primary-mint);">${s6.total_citations || (s6.citations ? s6.citations.length : 0)}</span>
                        </div>
                        <div class="diag-metric-pill">
                            <span class="diag-metric-label">Database Commit</span>
                            <span class="diag-metric-value" style="font-size:0.95rem; color:var(--primary-mint);">
                                ${s6.saved_to_db ? '✓ Ingested' : 'Preview Mode'}
                            </span>
                        </div>
                    </div>

                    <div class="diag-box">
                        <div class="diag-box-title">Synthesized Citation Records</div>
                        ${s6.citations && s6.citations.length > 0 ? `
                            <div>
                                ${s6.citations.map(c => `
                                    <div style="background:#060d09; border:1px solid rgba(255,255,255,0.06); border-radius:6px; padding:0.75rem; margin-bottom:0.6rem;">
                                        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.35rem;">
                                            <strong style="color:var(--primary-mint);">@${escapeHtml(c.contributor)}</strong>
                                            <span class="role-badge" style="font-size:0.72rem;">${escapeHtml(c.role)}</span>
                                        </div>
                                        <div style="font-size:0.8rem; color:var(--text-main); font-style:italic; margin-bottom:0.35rem;">
                                            "${escapeHtml(c.context)}"
                                        </div>
                                        <div style="font-size:0.72rem; color:var(--text-dim);">
                                            ${c.observation_id ? `Observation #${c.observation_id}` : 'General / Contributor Mention'} • Source: ${escapeHtml(c.source)}
                                        </div>
                                    </div>
                                `).join('')}
                            </div>
                        ` : `<p style="font-size:0.85rem; color:var(--text-dim);">No citations compiled for this paper.</p>`}
                    </div>
                </div>
            </div>
        `;
    }

    function setupDiagTabListeners(prefix = 'diag') {
        const nav = document.getElementById(`${prefix}-nav`);
        if (!nav) return;
        const buttons = nav.querySelectorAll('.diag-nav-btn');
        buttons.forEach(btn => {
            btn.addEventListener('click', () => {
                const targetPaneId = btn.dataset.pane;
                buttons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');

                const container = document.getElementById(`${prefix}-wrap`);
                if (container) {
                    container.querySelectorAll('.diag-stage-pane').forEach(p => p.classList.remove('active'));
                    const target = document.getElementById(targetPaneId);
                    if (target) target.classList.add('active');
                }
            });
        });
    }

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }
});
