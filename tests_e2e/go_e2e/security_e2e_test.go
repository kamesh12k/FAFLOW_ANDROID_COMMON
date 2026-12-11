package go_e2e

import (
	"encoding/json"
	"fmt"
	"net/http"
	"testing"
	"time"
)

func TestLiveSecurityDiagnosticsSSRFAndActorRateLimit(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}
	token := obtainDevBearerToken(t, client, baseURL, "e2e-go-sec@college.edu", "InfraAdmin", "00000000-0000-4000-8000-000000000001")
	authHdr := map[string]string{"Authorization": "Bearer " + token}

	// Discover first node ID from NodeListResponse or provision a real node
	nodeID := ""
	listCode, listBody := doJSONRequest(t, client, http.MethodGet, baseURL+"/v1/nodes", authHdr, nil)
	if listCode == http.StatusOK {
		var nodeList struct {
			Items []struct {
				ID string `json:"id"`
			} `json:"items"`
		}
		if err := json.Unmarshal(listBody, &nodeList); err == nil && len(nodeList.Items) > 0 && nodeList.Items[0].ID != "" {
			nodeID = nodeList.Items[0].ID
		}
	}
	if nodeID == "" {
		createNodeCode, createNodeBody := doJSONRequest(
			t, client, http.MethodPost, baseURL+"/v1/nodes", authHdr,
			map[string]interface{}{
				"hostname":     fmt.Sprintf("e2e-go-sec-%d", time.Now().UnixNano()%1000000),
				"primary_ipv4": "10.60.0.10",
				"primary_mac":  "52:54:00:60:00:10",
				"arch":         "x86_64",
			},
		)
		if createNodeCode != http.StatusOK && createNodeCode != http.StatusCreated && createNodeCode != http.StatusAccepted {
			t.Fatalf("failed to provision node for diagnostics test: status=%d body=%s", createNodeCode, string(createNodeBody))
		}
		var createdNode struct {
			NodeID string `json:"node_id"`
		}
		if err := json.Unmarshal(createNodeBody, &createdNode); err != nil || createdNode.NodeID == "" {
			t.Fatalf("invalid POST /v1/nodes response: %s", string(createNodeBody))
		}
		nodeID = createdNode.NodeID
	}

	// 1. SSRF targets must be blocked (Status == "BLOCKED" or 403)
	ssrfTargets := []string{"169.254.169.254", "10.0.0.1", "127.0.0.1"}
	for _, target := range ssrfTargets {
		code, body := doJSONRequest(
			t,
			client,
			http.MethodPost,
			baseURL+"/v1/nodes/"+nodeID+"/diagnose",
			authHdr,
			map[string]interface{}{
				"tool":       "ping",
				"target":     target,
				"parameters": map[string]int{"count": 1},
			},
		)
		if code == http.StatusForbidden {
			continue
		}
		if code != http.StatusOK {
			t.Fatalf("unexpected HTTP status %d for SSRF target %s: %s", code, target, string(body))
		}
		var res struct {
			Status string `json:"status"`
		}
		if err := json.Unmarshal(body, &res); err != nil || res.Status != "BLOCKED" {
			t.Fatalf("expected BLOCKED for SSRF target %s, got %s", target, string(body))
		}
	}

	// 2. Per-actor rate limit (10/min): 11th request must be BLOCKED or 429
	blocked := false
	for i := 0; i < 12; i++ {
		code, body := doJSONRequest(
			t,
			client,
			http.MethodPost,
			baseURL+"/v1/nodes/"+nodeID+"/diagnose",
			authHdr,
			map[string]interface{}{
				"tool":       "dns-query",
				"target":     "example.com",
				"parameters": map[string]string{"record_type": "A"},
			},
		)
		if code == http.StatusTooManyRequests {
			blocked = true
			break
		}
		if code == http.StatusOK {
			var res struct {
				Status string `json:"status"`
			}
			if err := json.Unmarshal(body, &res); err == nil && res.Status == "BLOCKED" {
				blocked = true
				break
			}
		}
	}
	if !blocked {
		t.Fatal("expected per-actor diagnostic rate limit (10/min) to block within 12 requests")
	}
}

func TestLiveSecurityTwoPersonQuorumSelfApprovalRejected(t *testing.T) {
	baseURL := liveBaseURL(t)
	client := &http.Client{Timeout: 5 * time.Second}
	proposerTok := obtainDevBearerToken(t, client, baseURL, "e2e-go-quorum@college.edu", "PlatformAdmin", "00000000-0000-4000-8000-000000000001")
	proposerHdr := map[string]string{"Authorization": "Bearer " + proposerTok}

	createCode, createBody := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/v1/approvals/requests",
		proposerHdr,
		map[string]interface{}{
			"operation_type": "NODE_REMEDIATE",
			"resource_kind":  "NODE",
			"action":         "RESTART",
			"risk_tier":      "Tier 3",
			"justification":  "E2E self-approval rejection probe",
		},
	)
	if createCode != http.StatusCreated {
		t.Fatalf("expected 201 on /v1/approvals/requests, got %d (%s)", createCode, string(createBody))
	}
	var created struct {
		ID string `json:"id"`
	}
	if err := json.Unmarshal(createBody, &created); err != nil || created.ID == "" {
		t.Fatalf("invalid /v1/approvals/requests response: %s", string(createBody))
	}

	approveCode, approveBody := doJSONRequest(
		t,
		client,
		http.MethodPost,
		baseURL+"/v1/approvals/requests/"+created.ID+"/approve",
		proposerHdr,
		map[string]string{},
	)
	if approveCode != http.StatusForbidden {
		t.Fatalf("expected 403 ErrSelfApprovalForbidden, got %d (%s)", approveCode, string(approveBody))
	}
}
