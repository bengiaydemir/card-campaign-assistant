package com.cardcampaign.api;

import com.cardcampaign.recommendation.UnknownMerchantException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.jspecify.annotations.Nullable;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.validation.FieldError;
import org.springframework.validation.ObjectError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/**
 * Error responses shaped like the Python API's: a 422 with
 * {@code {"detail": [{"type", "loc", "msg"}]}}, so a client shows each error under its field.
 * No response echoes the rejected value or an internal detail; those go to the server log.
 */
@RestControllerAdvice
public class ApiErrors extends ResponseEntityExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(ApiErrors.class);

    record FieldProblem(String type, List<Object> loc, String msg) {}

    record Problems(List<FieldProblem> detail) {}

    @Override
    protected @Nullable ResponseEntity<Object> handleMethodArgumentNotValid(
            MethodArgumentNotValidException ex, HttpHeaders headers, HttpStatusCode status,
            WebRequest request) {
        List<FieldProblem> problems = new ArrayList<>();
        for (ObjectError error : ex.getBindingResult().getAllErrors()) {
            List<Object> loc = new ArrayList<>(List.of("body"));
            if (error instanceof FieldError field) {
                loc.addAll(path(field.getField()));
            }
            problems.add(new FieldProblem(snakeCase(error.getCode()), loc, error.getDefaultMessage()));
        }
        return ResponseEntity.unprocessableContent().body(new Problems(problems));
    }

    /** Malformed JSON, a wrong type, an unknown field or an unknown channel. */
    @Override
    protected @Nullable ResponseEntity<Object> handleHttpMessageNotReadable(
            HttpMessageNotReadableException ex, HttpHeaders headers, HttpStatusCode status,
            WebRequest request) {
        // The parser's message quotes the input: it stays in the log, at debug level.
        log.debug("Unreadable request body", ex);
        return ResponseEntity.unprocessableContent().body(new Problems(List.of(new FieldProblem(
                "invalid_body", List.of("body"),
                "the body could not be read: check the field names, types and values"))));
    }

    @ExceptionHandler(UnknownMerchantException.class)
    ResponseEntity<Problems> unknownMerchant() {
        return ResponseEntity.unprocessableContent().body(new Problems(List.of(new FieldProblem(
                "unknown_merchant", List.of("body", "merchant_id"), "unknown merchant"))));
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Map<String, String>> unexpected(Exception ex) {
        log.error("Unhandled error", ex);
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                .body(Map.of("detail", "Internal server error"));
    }

    /** "cardIds[2]" becomes ["card_ids", 2], as Pydantic reports a list item. */
    static List<Object> path(String field) {
        List<Object> parts = new ArrayList<>();
        for (String part : field.split("[.\\[\\]]")) {
            if (part.isEmpty()) {
                continue;
            }
            parts.add(part.chars().allMatch(Character::isDigit) ? Integer.valueOf(part) : snakeCase(part));
        }
        return parts;
    }

    /** "cardIds" becomes "card_ids", "NotNull" becomes "not_null". */
    static String snakeCase(@Nullable String name) {
        if (name == null) {
            return "invalid";
        }
        return name.replaceAll("([a-z0-9])([A-Z])", "$1_$2").toLowerCase(Locale.ROOT);
    }
}
