# Strategies module - LSP implementations
from app.strategies.authentication import (
    AuthenticationStrategy,
    AuthenticationResult,
    DNIAuthenticator,
    CredentialAuthenticator,
    QRCodeAuthenticator,
)
from app.strategies.voting import (
    VotingMethod,
    VoteValidationResult,
    VoteResult,
    SingleChoiceVoting,
    MultipleChoiceVoting,
    RankedChoiceVoting,
)
from app.strategies.counting import (
    CountingStrategy,
    ElectionResultData,
    SimpleCountStrategy,
    ProportionalCountStrategy,
    RunoffCountStrategy,
)

__all__ = [
    # Authentication
    "AuthenticationStrategy",
    "AuthenticationResult",
    "DNIAuthenticator",
    "CredentialAuthenticator",
    "QRCodeAuthenticator",
    # Voting
    "VotingMethod",
    "VoteValidationResult",
    "VoteResult",
    "SingleChoiceVoting",
    "MultipleChoiceVoting",
    "RankedChoiceVoting",
    # Counting
    "CountingStrategy",
    "ElectionResultData",
    "SimpleCountStrategy",
    "ProportionalCountStrategy",
    "RunoffCountStrategy",
]
