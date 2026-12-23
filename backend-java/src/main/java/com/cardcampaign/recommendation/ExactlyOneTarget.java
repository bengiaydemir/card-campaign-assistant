package com.cardcampaign.recommendation;

import jakarta.validation.Constraint;
import jakarta.validation.ConstraintValidator;
import jakarta.validation.ConstraintValidatorContext;
import jakarta.validation.Payload;
import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;

/**
 * A request names exactly one of a merchant ("Migros") or a category ("a market"): a rule
 * across two fields, so a class-level constraint rather than one on either field.
 */
@Target(ElementType.TYPE)
@Retention(RetentionPolicy.RUNTIME)
@Constraint(validatedBy = ExactlyOneTarget.Validator.class)
public @interface ExactlyOneTarget {

    String message() default "give exactly one of merchant_id or category_id";

    Class<?>[] groups() default {};

    Class<? extends Payload>[] payload() default {};

    final class Validator implements ConstraintValidator<ExactlyOneTarget, RecommendationRequest> {
        @Override
        public boolean isValid(RecommendationRequest request, ConstraintValidatorContext context) {
            return request == null || (request.merchantId() == null) != (request.categoryId() == null);
        }
    }
}
