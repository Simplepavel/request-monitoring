package service

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"log"
	"strings"
	"time"
	"unicode/utf8"

	"github.com/Simplepavel/request-monitoring/go-api/internal/priority"
	"github.com/Simplepavel/request-monitoring/go-api/internal/repository"
)

var (
	ErrInvalidTicket               = errors.New("invalid ticket")
	ErrCannotAcceptTicket          = errors.New("ticket cannot be accepted")
	ErrCannotCompleteTicket        = errors.New("ticket cannot be completed")
	ErrCannotConfirmTicket         = errors.New("ticket cannot be confirmed")
	ErrCommentRequired             = errors.New("comment is required")
	ErrCannotReturnTicketForRework = errors.New("ticket cannot be returned for rework")
	ErrCannotResumeTicket          = errors.New("ticket cannot be resumed")
	ErrCannotRejectTicket          = errors.New("ticket cannot be rejected")
	ErrCannotResubmitTicket        = errors.New("ticket cannot be resubmitted")
	ErrCannotViewTicketHistory     = errors.New("ticket history is unavailable")
	ErrCannotViewTicketDetails     = errors.New("ticket details are unavailable")
	ErrIdempotencyConflict         = errors.New("idempotency key was reused with different ticket data")
	ErrCannotEditTicket            = errors.New("ticket cannot be edited")
	ErrCannotCancelTicket          = errors.New("ticket cannot be cancelled")
)

type TicketService struct {
	repo       *repository.Repository
	classifier priority.Classifier
}

func NewTicketService(repo *repository.Repository, classifier priority.Classifier) *TicketService {
	return &TicketService{
		repo:       repo,
		classifier: classifier,
	}
}

type CreateTicketInput struct {
	DormitoryID         int64
	BlockNumber         int
	RoomLetter          string
	LocationDescription string
	PositionID          int64
	Title               string
	Description         string
}

type CreatedTicket struct {
	ID            int64
	Priority      int
	PriorityState string
}

func (service *TicketService) CreateTicket(
	ctx context.Context,
	authorID int64,
	idempotencyKey string,
	input CreateTicketInput,
) (CreatedTicket, error) {
	if authorID <= 0 {
		return CreatedTicket{}, ErrInvalidTicket
	}

	input, err := validateAndNormalizeTicketInput(input)
	if err != nil {
		return CreatedTicket{}, err
	}
	idempotencyKey = strings.TrimSpace(idempotencyKey)
	if !validIdempotencyKey(idempotencyKey) {
		return CreatedTicket{}, ErrInvalidTicket
	}
	requestHash := ticketRequestHash(input)

	created, err := service.repo.CreateTicket(ctx, repository.NewTicket{
		AuthorID:            authorID,
		DormitoryID:         input.DormitoryID,
		BlockNumber:         input.BlockNumber,
		RoomLetter:          input.RoomLetter,
		LocationDescription: input.LocationDescription,
		PositionID:          input.PositionID,
		Title:               input.Title,
		Description:         input.Description,
		Priority:            3,
		PriorityState:       "pending",
		IdempotencyKey:      idempotencyKey,
		RequestHash:         requestHash,
	})
	if errors.Is(err, repository.ErrIdempotencyConflict) {
		return CreatedTicket{}, ErrIdempotencyConflict
	}
	if err != nil {
		return CreatedTicket{}, fmt.Errorf("создать заявку: %w", err)
	}

	return CreatedTicket{ID: created.ID, Priority: created.Priority, PriorityState: created.PriorityState}, nil
}

func validIdempotencyKey(value string) bool {
	if len(value) < 16 || len(value) > 64 {
		return false
	}
	for _, char := range value {
		if !(char >= 'a' && char <= 'z') &&
			!(char >= 'A' && char <= 'Z') &&
			!(char >= '0' && char <= '9') &&
			char != '-' && char != '_' && char != '.' {
			return false
		}
	}
	return true
}

func ticketRequestHash(input CreateTicketInput) string {
	canonical := fmt.Sprintf("%d\x00%d\x00%s\x00%s\x00%d\x00%s\x00%s",
		input.DormitoryID, input.BlockNumber, input.RoomLetter,
		input.LocationDescription, input.PositionID, input.Title, input.Description)
	hash := sha256.Sum256([]byte(canonical))
	return hex.EncodeToString(hash[:])
}

// RunPriorityWorker processes persisted jobs. A failed provider call leaves the
// saved ticket at priority 3 and schedules a retry instead of failing creation.
func (service *TicketService) RunPriorityWorker(ctx context.Context) {
	for ctx.Err() == nil {
		worked, err := service.processOnePriorityJob(ctx)
		if err != nil {
			log.Printf("ошибка фоновой классификации заявок: %v", err)
		}
		if worked {
			continue
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(3 * time.Second):
		}
	}
}

func (service *TicketService) processOnePriorityJob(ctx context.Context) (bool, error) {
	job, err := service.repo.ClaimTicketForPriority(ctx)
	if errors.Is(err, repository.ErrNoPriorityWork) {
		return false, nil
	}
	if err != nil {
		return false, err
	}

	requestCtx, cancel := context.WithTimeout(ctx, 60*time.Second)
	defer cancel()
	if service.classifier == nil {
		err = errors.New("сервис приоритетов не настроен")
	} else {
		var result priority.Result
		result, err = service.classifier.Classify(requestCtx, priority.Request{
			Position:    job.Position,
			Title:       job.Title,
			Description: job.Description,
		})
		if err == nil {
			err = service.repo.SaveTicketPriority(requestCtx, job.ID, result.Priority)
		}
	}
	if errors.Is(err, repository.ErrTicketUnavailable) {
		// The ticket was edited, cancelled, or manually re-prioritized while the
		// external classifier was working. Its new state wins.
		return true, nil
	}
	if err != nil {
		if retryErr := service.repo.MarkTicketPriorityUnavailable(ctx, job.ID); retryErr != nil {
			return true, fmt.Errorf("классификация не удалась (%v), не удалось назначить повтор: %w", err, retryErr)
		}
		log.Printf("приоритет заявки %d временно не определён; сохранён приоритет 3: %v", job.ID, err)
	}
	return true, nil
}

func (service *TicketService) GetAvailableTickets(
	ctx context.Context,
	executorID int64,
) ([]repository.AvailableTicket, error) {
	tickets, err := service.repo.GetAvailableTickets(ctx, executorID)
	if err != nil {
		return nil, fmt.Errorf("получить очередь исполнителя: %w", err)
	}

	return tickets, nil
}

func (service *TicketService) AcceptTicket(
	ctx context.Context,
	executorID int64,
	ticketID int64,
) error {
	if executorID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	err := service.repo.AcceptTicket(ctx, ticketID, executorID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotAcceptTicket
	}
	if err != nil {
		return fmt.Errorf("принять заявку: %w", err)
	}

	return nil
}

func (service *TicketService) CompleteTicket(
	ctx context.Context,
	executorID int64,
	ticketID int64,
) error {
	if executorID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	err := service.repo.CompleteTicket(ctx, ticketID, executorID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotCompleteTicket
	}
	if err != nil {
		return fmt.Errorf("завершить работу по заявке: %w", err)
	}

	return nil
}

func (service *TicketService) ConfirmTicket(
	ctx context.Context,
	residentID int64,
	ticketID int64,
) error {
	if residentID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	err := service.repo.ConfirmTicket(ctx, ticketID, residentID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotConfirmTicket
	}
	if err != nil {
		return fmt.Errorf("подтвердить выполнение заявки: %w", err)
	}

	return nil
}

func (service *TicketService) ReturnTicketForRework(
	ctx context.Context,
	residentID int64,
	ticketID int64,
	comment string,
) error {
	if residentID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	comment = strings.TrimSpace(comment)
	if comment == "" {
		return ErrCommentRequired
	}

	err := service.repo.ReturnTicketForRework(
		ctx,
		ticketID,
		residentID,
		comment,
	)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotReturnTicketForRework
	}
	if err != nil {
		return fmt.Errorf("вернуть заявку на доработку: %w", err)
	}

	return nil
}

func (service *TicketService) GetAssignedTickets(
	ctx context.Context,
	executorID int64,
) ([]repository.AssignedTicket, error) {
	tickets, err := service.repo.GetAssignedTickets(ctx, executorID)
	if err != nil {
		return nil, fmt.Errorf("получить назначенные заявки исполнителя: %w", err)
	}

	return tickets, nil
}

func (service *TicketService) ResumeTicket(
	ctx context.Context,
	executorID int64,
	ticketID int64,
) error {
	if executorID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	err := service.repo.ResumeTicket(ctx, ticketID, executorID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotResumeTicket
	}
	if err != nil {
		return fmt.Errorf("возобновить работу по заявке: %w", err)
	}

	return nil
}

func (service *TicketService) RejectTicket(
	ctx context.Context,
	executorID int64,
	ticketID int64,
	comment string,
) error {
	if executorID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	comment = strings.TrimSpace(comment)
	if comment == "" {
		return ErrCommentRequired
	}

	err := service.repo.RejectTicket(ctx, ticketID, executorID, comment)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotRejectTicket
	}
	if err != nil {
		return fmt.Errorf("отклонить заявку: %w", err)
	}

	return nil
}

func validateAndNormalizeTicketInput(
	input CreateTicketInput,
) (CreateTicketInput, error) {
	if input.DormitoryID <= 0 || input.PositionID <= 0 {
		return input, ErrInvalidTicket
	}

	floor := input.BlockNumber / 100
	block := input.BlockNumber % 100
	if floor < 1 || block < 1 || block > 99 {
		return input, ErrInvalidTicket
	}

	input.RoomLetter = strings.TrimSpace(input.RoomLetter)
	if input.RoomLetter != "" && input.RoomLetter != "а" && input.RoomLetter != "б" {
		return input, ErrInvalidTicket
	}

	input.LocationDescription = strings.TrimSpace(input.LocationDescription)
	input.Title = strings.TrimSpace(input.Title)
	input.Description = strings.TrimSpace(input.Description)
	if input.Description == "" ||
		utf8.RuneCountInString(input.Title) > 255 ||
		utf8.RuneCountInString(input.LocationDescription) > 255 ||
		utf8.RuneCountInString(input.Description) > 5000 {
		return input, ErrInvalidTicket
	}

	return input, nil
}

func (service *TicketService) ResubmitTicket(
	ctx context.Context,
	residentID int64,
	ticketID int64,
	input CreateTicketInput,
) error {
	if residentID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}

	input, err := validateAndNormalizeTicketInput(input)
	if err != nil {
		return err
	}

	if err := service.repo.CanResubmitTicket(ctx, ticketID, residentID); err != nil {
		if errors.Is(err, repository.ErrTicketUnavailable) {
			return ErrCannotResubmitTicket
		}
		return fmt.Errorf("проверить повторную отправку заявки: %w", err)
	}

	err = service.repo.ResubmitTicket(
		ctx,
		ticketID,
		residentID,
		repository.TicketUpdate{
			DormitoryID:         input.DormitoryID,
			BlockNumber:         input.BlockNumber,
			RoomLetter:          input.RoomLetter,
			LocationDescription: input.LocationDescription,
			PositionID:          input.PositionID,
			Title:               input.Title,
			Description:         input.Description,
			Priority:            3,
		},
	)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotResubmitTicket
	}
	if err != nil {
		return fmt.Errorf("повторно отправить заявку: %w", err)
	}

	return nil
}

func (service *TicketService) EditPendingTicket(
	ctx context.Context,
	residentID int64,
	ticketID int64,
	input CreateTicketInput,
) error {
	if residentID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}
	input, err := validateAndNormalizeTicketInput(input)
	if err != nil {
		return err
	}
	err = service.repo.EditPendingTicket(ctx, ticketID, residentID, repository.TicketUpdate{
		DormitoryID: input.DormitoryID, BlockNumber: input.BlockNumber,
		RoomLetter: input.RoomLetter, LocationDescription: input.LocationDescription,
		PositionID: input.PositionID, Title: input.Title, Description: input.Description,
		Priority: 3,
	})
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotEditTicket
	}
	if err != nil {
		return fmt.Errorf("изменить заявку: %w", err)
	}
	return nil
}

func (service *TicketService) CancelTicket(ctx context.Context, residentID, ticketID int64) error {
	if residentID <= 0 || ticketID <= 0 {
		return ErrInvalidTicket
	}
	err := service.repo.CancelTicket(ctx, ticketID, residentID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return ErrCannotCancelTicket
	}
	if err != nil {
		return fmt.Errorf("отменить заявку: %w", err)
	}
	return nil
}

func (service *TicketService) GetResidentTickets(
	ctx context.Context,
	residentID int64,
) ([]repository.ResidentTicket, error) {
	if residentID <= 0 {
		return nil, ErrInvalidTicket
	}

	tickets, err := service.repo.GetResidentTickets(ctx, residentID)
	if err != nil {
		return nil, fmt.Errorf("получить заявки жителя: %w", err)
	}

	return tickets, nil
}

func (service *TicketService) GetTicketHistory(
	ctx context.Context,
	userID int64,
	ticketID int64,
) ([]repository.TicketHistoryEvent, error) {
	if userID <= 0 || ticketID <= 0 {
		return nil, ErrInvalidTicket
	}

	events, err := service.repo.GetTicketHistory(ctx, ticketID, userID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return nil, ErrCannotViewTicketHistory
	}
	if err != nil {
		return nil, fmt.Errorf("получить историю заявки: %w", err)
	}

	return events, nil
}

func (service *TicketService) AutoCloseExpiredTickets(
	ctx context.Context,
	confirmationTimeout time.Duration,
) (int64, error) {
	closedCount, err := service.repo.AutoCloseExpiredTickets(
		ctx,
		confirmationTimeout,
	)
	if err != nil {
		return 0, fmt.Errorf("автоматически закрыть просроченные заявки: %w", err)
	}

	return closedCount, nil
}

func (service *TicketService) GetTicketDetails(
	ctx context.Context,
	userID int64,
	ticketID int64,
) (repository.TicketDetails, error) {
	if userID <= 0 || ticketID <= 0 {
		return repository.TicketDetails{}, ErrInvalidTicket
	}

	ticket, err := service.repo.GetTicketDetails(ctx, ticketID, userID)
	if errors.Is(err, repository.ErrTicketUnavailable) {
		return repository.TicketDetails{}, ErrCannotViewTicketDetails
	}
	if err != nil {
		return repository.TicketDetails{}, fmt.Errorf("получить подробности заявки: %w", err)
	}

	return ticket, nil
}
