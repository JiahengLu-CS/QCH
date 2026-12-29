class QCHError(Exception):
    """Base SDK exception."""
class InvalidQuery(QCHError, ValueError): pass
class ResultLimitExceeded(QCHError): pass
class QueryTimeout(QCHError, TimeoutError): pass
class ReadOnlyError(QCHError): pass
class InvalidDatabase(QCHError): pass
class CircuitNotFound(QCHError, KeyError): pass
class ImportDependencyError(QCHError, ImportError): pass
class CircuitImportError(QCHError, ValueError): pass
