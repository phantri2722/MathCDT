# GOALS
This document determines four types of goals: organizational goals, product/system goals, user goals, and model goals.

**NOTE** that we define goals are high-level requirements and this is just the goal document for the first version of this system.

## ORGANIZATIONAL GOALS

| ID | Organizational goal |
| --- | --- |
| **OG1** | Contribute to expanding access to effecetive mathematics learning support for Vietnamse students. |
| **OG2** | Promote inclusive mathematics learnign by extending suport to leawrneres with mathematical difficulties including t hose with dyscalculia. |

### Leading indicator
Since organizational objecttives are often high-level and pursue long-term goals that are difficult to measure now, often leading indicators are used as more readily observable proxy measures that are expected to correlate with future organizational success.

**NOTE** that we now just determine the leading indicators for OG1

| ID | Leading indicator | Measurement | Why |
| --- | --- | --- | --- |
| **LI1** | **Student reached** | Number of distinct Vietnamese students who submit mathematical work and receive feedback or tutoring during a defined reporting period. | Indicates how many students obtain support. |
| **LI2** | **Successful access to support** | Percentage of students attempting to use MathCDT who successfully reach step feedback or tutoring without a blocking access or interaction problem. | Indicates how reliably students trying to obtain support can do so. |
| **LI3** | **Students able to act on assisstance** | Percentage of sampled assistance episodes where the student can explain the guidance and make a valid revision or next step | Indicates whether students can understand and use the help. |
| **LI4** | **Early improvement in independent performance** | Change in unaided performance on comparable exercises before and after a short practice period | Indicates whether understanding carries into independent work. |

## PRODUCT GOALS

| ID | Product goal |
| --- | --- |
| **PG1** | Provide a personalized tutor |
| **PG2** | Help students understand and recover from mathematical difficulties. |
| **PG3** | Help improvinng the student's independent problem-solving ability. |
| **PG4** | Preserve student agency throughout learning and practice. |
| **PG5** | Provide mathematically reliable support with clear limitations. |
| **PG6** | Provide a product which is understandable and usable. |
| **PG7** | Extend the product's suitability for learners with mathematical difficulties, including those with dyscalculia. |

## USER GOALS
**NOTE** that in this document we just determine only the student's goal when using our system.

| ID | Student goal | Supporting product goals |
| --- | --- | --- |
| **UG1** | **I want to understand why mathematical steps and rules work** | PG1, PG5, PG6 |
| **UG2** | **When I get stuck or make a mistake, I want to understand the difficulty and continue solving.** | PG1, PG2 |
| **UG3** | **I want to become able to solve similar problems independently.** | PG1, PG2, PG3 |
| **UG4** | **I want to work in my own way and choose how much help I receive.** | PG4 |

## MODEL GOALS
**NOTE** that in the first version we will use an existing LLM called through its API, so the model goals describe only the quality and tutoring behavior.

| ID | Model goal | Supporting product goals |
| --- | --- | --- |
| **MG1** | **Accurately interpret and address the student’s question in the context of their mathematical work.** | PG1, PG2 |
| **MG2** | **Generate mathematically sound explanations and examples consistent with verified work.** | PG5 |
| **MG3** | **Adapt explanations to the student’s expressed needs and available learning evidence.** | PG1 |
| **MG4** | **Communicate mathematical ideas clearly in Vietnamese appropriate for the intended students.** | PG6 |
| **MG5** | **Provide guidance that supports student reasoning while respecting the amount of assistance requested.** | PG3, PG4 |
| **MG6** | **Maintain coherent and responsive tutoring across successive exchanges.** | PG1, PG2 |
| **MG7** | **Express uncertainty appropriately and avoid unsupported claims about mathematics or the student’s understanding.** | PG1, PG5 |