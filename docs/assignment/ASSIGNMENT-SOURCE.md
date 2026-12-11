# SPREADME DIGITAL — AI Software Engineer Practical Assignment

**AI-Native Software Development Challenge**  
**Confidential — Candidate Evaluation Material**

> Source transcription of the candidate-provided 5-page PDF. The original PDF is attached in the ChatGPT conversation; this Markdown preserves the assignment requirements for repository use.

## 1. Assignment overview
- Assignment: AI-Powered Website QA System.
- Recommended time: 6–8 hours of focused work.
- Submission: source code + documentation + AI usage log + final report.
- AI tools: any available AI/coding tools.
- Primary goal: demonstrate AI-native engineering ability, not just coding ability.

## 2. Product challenge
Build **Smart Website QA Agent**. A user provides a website URL and the application automatically analyzes the website for common quality issues and produces a useful QA report.

The requirement is intentionally brief. The candidate must discover missing requirements, make reasonable assumptions, identify questions, define scope, and create an implementation plan.

## 3. Expected core capabilities
- Accept and validate a website URL.
- Discover pages/URLs (for example through sitemap.xml and/or controlled crawling).
- Allow analysis of the full website or a single page.
- Identify broken links and inaccessible URLs.
- Identify broken or missing images.
- Check page title and meta description.
- Check H1 usage and basic heading structure.
- Identify obvious spelling/content issues.
- Identify CTA buttons/links and their destinations where reasonably detectable.
- Capture basic console/runtime errors where technically practical.
- Perform basic responsive checks at selected viewport sizes.
- Perform basic accessibility checks.
- Generate a structured QA report showing issue, severity, page, evidence, and suggested action.

## 4. AI-powered element
Use AI meaningfully; it must add value rather than exist only as a chatbot. Possible uses:
- Classify or summarize detected issues.
- Identify likely content/spelling problems.
- Generate human-readable recommendations.
- Prioritize issues based on impact.
- Summarize overall QA findings.

The candidate chooses the AI model/provider, framework, database, crawler approach, and testing tools, and explains important choices.

## 5. AI-native development process
Demonstrate the full journey:
1. **Discovery:** understand the problem; identify assumptions, questions, requirements, scope, and risks.
2. **Research:** use AI and other resources to investigate architecture, libraries, approaches, and technical risks.
3. **Planning:** create architecture, implementation strategy, milestones, and task breakdown.
4. **Execution:** implement using AI tools where useful while reviewing and owning resulting code.
5. **Testing:** test functionality, edge cases, failures, and important quality characteristics.
6. **Debugging:** demonstrate investigation and resolution of at least one realistic issue.
7. **Change Request:** handle a new requirement after initial implementation.
8. **Final Report:** summarize solution, AI usage, decisions, limitations, and next steps.

## 6. Required documentation
- `01-discovery.md` — problem understanding, assumptions, questions, functional/non-functional requirements, scope.
- `02-ai-research.md` — important AI research, prompts, responses/insights, decisions, rejected approaches.
- `03-plan.md` — architecture, data flow, technology choices, milestones, implementation strategy.
- `04-task-list.md` — task/epic breakdown with dependencies and acceptance criteria.
- `05-ai-usage.md` — tools, meaningful prompts, what AI generated, what was changed/rejected.
- `06-testing.md` — test strategy, test cases, results, known gaps.
- `07-execution-log.md` — important task-level implementation/debugging notes.
- `FINAL-REPORT.md` — solution summary, architecture, AI usage, limitations, future improvements.

## 7. Task breakdown expectations
For important tasks include:
- Task ID and title.
- Description.
- Dependencies.
- Acceptance criteria.
- Expected output.
- Estimated effort.
- AI tool used (if applicable).

## 8. AI usage expectations
- Do not blindly copy AI-generated code.
- Review and understand generated code.
- Document important prompts and reasoning behind accepting/rejecting AI suggestions.
- Identify at least one issue, limitation, or incorrect assumption introduced by AI and explain how it was caught.
- Use AI for planning, research, coding, testing, debugging, documentation, or other useful work.
- Clearly distinguish the candidate's engineering decisions from AI-generated suggestions.

The desired process is: **Requirement → Research → AI assistance → Developer judgment → Implementation → Validation → Testing → Improvement.**

## 9. Mandatory change request
After completing the initial version, add support for running QA against a **SINGLE PAGE** instead of the entire website.

Before implementation, document:
- Impact analysis.
- Updated requirements.
- Updated task(s).
- Any architecture changes.
- Implementation approach.
- Tests added/updated.

## 10. Debugging challenge
Demonstrate a real defect investigation, either discovered or deliberately introduced as a controlled issue. Document:
- How it was reproduced.
- Initial hypothesis.
- AI assistance used.
- Investigation performed.
- Root cause.
- Fix.
- Verification.

## 11. Final submission
- Working source code repository.
- README with setup and run instructions.
- Required documentation files.
- AI usage/prompt documentation.
- Test results.
- Sample QA report generated by the application.
- Final report.
- Environment/configuration instructions required to run the project.

## 12. Evaluation areas
| Area | Weight |
|---|---:|
| Requirement understanding & problem solving | 15% |
| Planning & task decomposition | 10% |
| AI utilization & prompting | 15% |
| Ability to validate/review AI output | 15% |
| Software implementation | 15% |
| Debugging & engineering reasoning | 10% |
| Testing & quality | 5% |
| Architecture & technical decisions | 10% |
| Documentation & communication | 5% |

## 13. What they are looking for
- Ability to work from incomplete requirements.
- Strong curiosity and structured problem solving.
- Ability to use AI as an engineering multiplier rather than a code-copying tool.
- Ability to question, validate, and improve AI output.
- Good understanding of software fundamentals.
- Ability to break work into manageable tasks.
- Good debugging and testing habits.
- Clear technical communication.
- Ownership of the final solution.

There is no single correct technology stack. The evaluator is interested in reasoning and quality of process. Make reasonable assumptions, document them, and be prepared to explain decisions.

**Spreadme Digital — AI-Native Engineering Practical.**
