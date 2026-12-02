PRAGMA foreign_keys=ON;
CREATE TABLE businesses(id TEXT PRIMARY KEY,name TEXT NOT NULL,region TEXT NOT NULL DEFAULT '',verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN(0,1)),matching_consent INTEGER NOT NULL DEFAULT 0 CHECK(matching_consent IN(0,1)),remote INTEGER NOT NULL DEFAULT 0 CHECK(remote IN(0,1)),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE capabilities(business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,kind TEXT NOT NULL CHECK(kind IN('need','offer')),tag TEXT NOT NULL,PRIMARY KEY(business_id,kind,tag));
CREATE TABLE leads(id TEXT PRIMARY KEY,business_id TEXT NOT NULL REFERENCES businesses(id),source_url TEXT,stage TEXT NOT NULL DEFAULT 'discovered' CHECK(stage IN('discovered','verified','audited','approved','contacted','booked','won','lost')),outreach_allowed INTEGER NOT NULL DEFAULT 0 CHECK(outreach_allowed IN(0,1)),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE opportunities(id TEXT PRIMARY KEY,title TEXT NOT NULL,source_url TEXT NOT NULL,deadline TEXT,status TEXT NOT NULL DEFAULT 'unverified' CHECK(status IN('unverified','verified','closed')),created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE sales_activity(id TEXT PRIMARY KEY,lead_id TEXT NOT NULL REFERENCES leads(id),actor_id TEXT NOT NULL,activity_type TEXT NOT NULL,notes TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX idx_leads_stage ON leads(stage);
CREATE INDEX idx_capabilities_tag ON capabilities(kind,tag);
CREATE INDEX idx_opportunities_deadline ON opportunities(deadline);
