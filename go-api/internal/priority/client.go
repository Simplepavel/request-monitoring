package priority

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strings"
	"time"
)

var ErrUnavailable = errors.New("priority service is unavailable")

const maxResponseSize = 64 * 1024

// Request is the data Go sends to the C++ priority service.
type Request struct {
	Position    string `json:"position"`
	Title       string `json:"title"`
	Description string `json:"description"`
}

// Result is the classification returned by the C++ priority service.
// Priority uses 1 for the most urgent ticket and 4 for the least urgent.
type Result struct {
	Priority int `json:"priority"`
}

type Classifier interface {
	Classify(ctx context.Context, request Request) (Result, error)
}

type HTTPClient struct {
	endpoint string
	client   *http.Client
}

func NewHTTPClient(endpoint string) (*HTTPClient, error) {
	endpoint = strings.TrimSpace(endpoint)
	parsed, err := url.ParseRequestURI(endpoint)
	if err != nil || parsed.Host == "" || (parsed.Scheme != "http" && parsed.Scheme != "https") {
		return nil, fmt.Errorf("некорректный адрес сервиса приоритетов")
	}

	return &HTTPClient{
		endpoint: endpoint,
		client: &http.Client{
			// Даём C++-сервису время завершить запрос к модели и вернуть ответ.
			Timeout: 15 * time.Second,
		},
	}, nil
}

func (client *HTTPClient) Classify(
	ctx context.Context,
	input Request,
) (Result, error) {
	body, err := json.Marshal(input)
	if err != nil {
		return Result{}, fmt.Errorf("подготовить запрос приоритизации: %w", err)
	}

	req, err := http.NewRequestWithContext(
		ctx,
		http.MethodPost,
		client.endpoint,
		bytes.NewReader(body),
	)
	if err != nil {
		return Result{}, fmt.Errorf("создать запрос приоритизации: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")
	// Этот endpoint предназначен для backend-соединения, а не для браузера.
	req.Header.Set("Accept", "application/json")

	response, err := client.client.Do(req)
	if err != nil {
		return Result{}, fmt.Errorf("%w: %v", ErrUnavailable, err)
	}
	defer response.Body.Close()

	if response.StatusCode != http.StatusOK {
		return Result{}, fmt.Errorf("%w: unexpected HTTP status %d", ErrUnavailable, response.StatusCode)
	}

	responseBody, err := io.ReadAll(io.LimitReader(response.Body, maxResponseSize+1))
	if err != nil {
		return Result{}, fmt.Errorf("%w: read response: %v", ErrUnavailable, err)
	}
	if len(responseBody) > maxResponseSize {
		return Result{}, fmt.Errorf("%w: response is too large", ErrUnavailable)
	}

	var result Result
	if err := json.Unmarshal(responseBody, &result); err != nil {
		return Result{}, fmt.Errorf("%w: invalid JSON response", ErrUnavailable)
	}

	if result.Priority < 1 || result.Priority > 4 {
		return Result{}, fmt.Errorf("%w: invalid priority", ErrUnavailable)
	}

	return result, nil
}
