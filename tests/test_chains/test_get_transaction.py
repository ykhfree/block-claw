"""Tests for ChainClient.get_transaction() across all chains."""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from blockclaw.chains.base_client import ChainClient
from blockclaw.errors import RPCError
from blockclaw.types import ChainId, TokenAmount, TransactionInfo, TransactionResult
from blockclaw.wallet.base import BaseWallet


class TestTransactionInfoType:
    """TransactionInfo dataclass basic behavior."""

    def test_create_transaction_info(self):
        info = TransactionInfo(
            tx_hash="0xabc123",
            chain=ChainId.ETHEREUM,
            sender="0xSender",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )
        assert info.tx_hash == "0xabc123"
        assert info.sender == "0xSender"
        assert info.recipient == "0xRecipient"
        assert info.success is True
        assert info.finalized is True
        assert info.confirmations == 12

    def test_transaction_info_is_frozen(self):
        info = TransactionInfo(
            tx_hash="0x1",
            chain=ChainId.SOLANA,
            sender="sender",
            recipient="recipient",
            amount=TokenAmount(amount=100, decimals=9, symbol="SOL"),
            success=True,
            confirmations=1,
            finalized=True,
        )
        with pytest.raises(AttributeError):
            info.tx_hash = "0x2"  # type: ignore[misc]

    def test_transaction_info_raw_data_default_none(self):
        info = TransactionInfo(
            tx_hash="0x1",
            chain=ChainId.ETHEREUM,
            sender="s",
            recipient="r",
            amount=TokenAmount(amount=0, decimals=18, symbol="ETH"),
            success=True,
            confirmations=0,
            finalized=False,
        )
        assert info.raw_data is None


class FakeWallet:
    def __init__(self, chain: ChainId, address: str = "0xFake") -> None:
        self._chain = chain
        self._address = address

    @property
    def chain(self) -> ChainId:
        return self._chain

    @property
    def is_hardware(self) -> bool:
        return False

    def get_address(self) -> str:
        return self._address

    def sign_transaction(self, transaction: Any) -> bytes:
        return b"fake"


class FakeChainClientWithGetTx:
    """ChainClient that implements get_transaction."""

    def __init__(self, chain_id: ChainId = ChainId.ETHEREUM):
        self._chain_id = chain_id

    @property
    def chain_id(self) -> ChainId:
        return self._chain_id

    async def get_balance(self, address: str, token: str = "native") -> TokenAmount:
        return TokenAmount(amount=0, decimals=18, symbol="ETH")

    async def get_token_balance(self, address: str, token_mint: str) -> TokenAmount:
        return TokenAmount(amount=0, decimals=18, symbol="ETH")

    async def send_transaction(
        self, wallet: BaseWallet, to: str, amount: TokenAmount
    ) -> TransactionResult:
        return TransactionResult(success=True, tx_hash="0xFake", chain=self._chain_id)

    async def swap(
        self, wallet: BaseWallet, from_token: str, to_token: str, amount: TokenAmount
    ) -> TransactionResult:
        return TransactionResult(success=False, tx_hash=None, chain=self._chain_id, error="stub")

    async def get_transaction(self, tx_hash: str) -> TransactionInfo:
        return TransactionInfo(
            tx_hash=tx_hash,
            chain=self._chain_id,
            sender="0xSender",
            recipient="0xRecipient",
            amount=TokenAmount(amount=1_000_000, decimals=6, symbol="USDC"),
            success=True,
            confirmations=12,
            finalized=True,
        )


class TestChainClientProtocol:
    def test_fake_with_get_tx_satisfies_protocol(self):
        client = FakeChainClientWithGetTx()
        assert isinstance(client, ChainClient)

    @pytest.mark.asyncio
    async def test_get_transaction_returns_transaction_info(self):
        client = FakeChainClientWithGetTx()
        info = await client.get_transaction("0xTx123")
        assert isinstance(info, TransactionInfo)
        assert info.tx_hash == "0xTx123"


# ---------------------------------------------------------------------------
# Solana get_transaction tests
# ---------------------------------------------------------------------------

SOLANA_TX_HASH = "5AvkKsMBgmL4nr9VuSyNBFCHx3ZnR5GxAnE7zRGcCVdnJbmx"

SOLANA_RPC_RESPONSE_SUCCESS = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": {
        "slot": 123456789,
        "meta": {
            "err": None,
            "fee": 5000,
        },
        "transaction": {
            "message": {
                "accountKeys": [
                    {"pubkey": "SenderAddress111111111111111111111111111111", "signer": True},
                    {"pubkey": "RecipientAddr222222222222222222222222222222", "signer": False},
                ],
                "instructions": [
                    {
                        "parsed": {
                            "type": "transfer",
                            "info": {
                                "source": "SenderAddress111111111111111111111111111111",
                                "destination": "RecipientAddr222222222222222222222222222222",
                                "lamports": 1_000_000_000,
                            },
                        },
                        "program": "system",
                    }
                ],
            }
        },
    },
}

SOLANA_RPC_RESPONSE_FAILED = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": {
        "slot": 123456789,
        "meta": {
            "err": {"InstructionError": [0, "InsufficientFunds"]},
            "fee": 5000,
        },
        "transaction": {
            "message": {
                "accountKeys": [
                    {"pubkey": "SenderAddress111111111111111111111111111111", "signer": True},
                ],
                "instructions": [],
            }
        },
    },
}

SOLANA_RPC_RESPONSE_NOT_FOUND = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": None,
}


class TestSolanaGetTransaction:
    """Tests for SolanaChainClient.get_transaction()."""

    def _make_client(self):
        from blockclaw.chains.solana.client import SolanaChainClient
        from blockclaw.rpc.manager import RPCManager

        rpc = MagicMock(spec=RPCManager)
        rpc.get_url.return_value = "http://localhost:8899"
        return SolanaChainClient(rpc_manager=rpc)

    @pytest.mark.asyncio
    async def test_successful_transaction(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", return_value=SOLANA_RPC_RESPONSE_SUCCESS):
            info = await client.get_transaction(SOLANA_TX_HASH)

        assert isinstance(info, TransactionInfo)
        assert info.tx_hash == SOLANA_TX_HASH
        assert info.chain == ChainId.SOLANA
        assert info.success is True
        assert info.sender == "SenderAddress111111111111111111111111111111"
        assert info.recipient == "RecipientAddr222222222222222222222222222222"
        assert info.amount.amount == 1_000_000_000
        assert info.amount.symbol == "SOL"

    @pytest.mark.asyncio
    async def test_failed_transaction(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", return_value=SOLANA_RPC_RESPONSE_FAILED):
            info = await client.get_transaction(SOLANA_TX_HASH)

        assert info.success is False
        assert info.chain == ChainId.SOLANA
        assert info.sender == "SenderAddress111111111111111111111111111111"

    @pytest.mark.asyncio
    async def test_transaction_not_found_raises_rpc_error(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", return_value=SOLANA_RPC_RESPONSE_NOT_FOUND):
            with pytest.raises(RPCError):
                await client.get_transaction("nonexistent_hash")

    @pytest.mark.asyncio
    async def test_rpc_request_uses_correct_method_and_params(self):
        client = self._make_client()
        with patch.object(
            client, "_rpc_request", return_value=SOLANA_RPC_RESPONSE_SUCCESS
        ) as mock_rpc:
            await client.get_transaction(SOLANA_TX_HASH)

        mock_rpc.assert_called_once_with(
            "getTransaction",
            [SOLANA_TX_HASH, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}],
        )


# ---------------------------------------------------------------------------
# EVM get_transaction tests
# ---------------------------------------------------------------------------

EVM_TX_HASH = "0xabcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890"


class TestEVMGetTransaction:
    """Tests for EVMChainClient.get_transaction()."""

    def _make_client(self):
        from unittest.mock import MagicMock

        from blockclaw.chains.evm.client import EVMChainClient
        from blockclaw.rpc.manager import RPCManager

        rpc = MagicMock(spec=RPCManager)
        rpc.get_url.return_value = "http://localhost:8545"

        client = EVMChainClient.__new__(EVMChainClient)
        client._chain_id = ChainId.ETHEREUM
        client._rpc = rpc
        client._rpc_url = "http://localhost:8545"
        client._decimals = 18
        client._symbol = "ETH"
        client._w3 = MagicMock()
        return client

    @pytest.mark.asyncio
    async def test_successful_transaction(self):
        client = self._make_client()

        mock_tx = MagicMock()
        mock_tx.__getitem__ = lambda self, key: {
            "from": "0xSender0000000000000000000000000000000001",
            "to": "0xRecipient000000000000000000000000000000002",
            "value": 1_000_000_000_000_000_000,  # 1 ETH in wei
        }[key]

        mock_receipt = MagicMock()
        mock_receipt.__getitem__ = lambda self, key: {"status": 1, "blockNumber": 18_000_000}[key]

        client._w3.eth.get_transaction.return_value = mock_tx
        client._w3.eth.get_transaction_receipt.return_value = mock_receipt
        client._w3.eth.block_number = 18_000_012

        info = await client.get_transaction(EVM_TX_HASH)

        assert isinstance(info, TransactionInfo)
        assert info.tx_hash == EVM_TX_HASH
        assert info.chain == ChainId.ETHEREUM
        assert info.success is True
        assert info.sender == "0xSender0000000000000000000000000000000001"
        assert info.recipient == "0xRecipient000000000000000000000000000000002"
        assert info.amount.amount == 1_000_000_000_000_000_000
        assert info.amount.symbol == "ETH"
        assert info.confirmations == 12
        assert info.finalized is True

    @pytest.mark.asyncio
    async def test_failed_transaction(self):
        client = self._make_client()

        mock_tx = MagicMock()
        mock_tx.__getitem__ = lambda self, key: {
            "from": "0xSender0000000000000000000000000000000001",
            "to": "0xRecipient000000000000000000000000000000002",
            "value": 500_000_000_000_000_000,
        }[key]

        mock_receipt = MagicMock()
        mock_receipt.__getitem__ = lambda self, key: {"status": 0, "blockNumber": 18_000_000}[key]

        client._w3.eth.get_transaction.return_value = mock_tx
        client._w3.eth.get_transaction_receipt.return_value = mock_receipt
        client._w3.eth.block_number = 18_000_005

        info = await client.get_transaction(EVM_TX_HASH)

        assert info.success is False
        assert info.confirmations == 5
        assert info.finalized is False

    @pytest.mark.asyncio
    async def test_transaction_not_found_raises_rpc_error(self):
        client = self._make_client()
        client._w3.eth.get_transaction.return_value = None

        with pytest.raises(RPCError):
            await client.get_transaction("0xnonexistent")

    @pytest.mark.asyncio
    async def test_rpc_exception_raises_rpc_error(self):
        client = self._make_client()
        client._w3.eth.get_transaction.side_effect = Exception("connection refused")

        with pytest.raises(RPCError):
            await client.get_transaction(EVM_TX_HASH)


# ---------------------------------------------------------------------------
# Tron get_transaction tests
# ---------------------------------------------------------------------------

TRON_TX_HASH = "abc123def456abc123def456abc123def456abc123def456abc123def456abc1"

TRON_TX_SUCCESS = {
    "txID": TRON_TX_HASH,
    "ret": [{"contractRet": "SUCCESS"}],
    "raw_data": {
        "contract": [
            {
                "parameter": {
                    "value": {
                        "owner_address": "TRonSenderAddress11111111111111111111111",
                        "to_address": "TRonRecipientAddr2222222222222222222222",
                        "amount": 1_000_000,  # 1 TRX in sun
                    }
                }
            }
        ]
    },
}

TRON_TX_FAILED = {
    "txID": TRON_TX_HASH,
    "ret": [{"contractRet": "REVERT"}],
    "raw_data": {
        "contract": [
            {
                "parameter": {
                    "value": {
                        "owner_address": "TRonSenderAddress11111111111111111111111",
                        "to_address": "TRonRecipientAddr2222222222222222222222",
                        "amount": 500_000,
                    }
                }
            }
        ]
    },
}


class TestTronGetTransaction:
    """Tests for TronChainClient.get_transaction()."""

    def _make_client(self):
        from blockclaw.chains.tron.client import TronChainClient
        from blockclaw.rpc.manager import RPCManager

        rpc = MagicMock(spec=RPCManager)
        rpc.get_url.return_value = "http://localhost:8090"

        client = TronChainClient.__new__(TronChainClient)
        client._rpc = rpc
        client._rpc_url = "http://localhost:8090"
        client._client = MagicMock()
        return client

    @pytest.mark.asyncio
    async def test_successful_transaction(self):
        client = self._make_client()
        client._client.get_transaction.return_value = TRON_TX_SUCCESS

        info = await client.get_transaction(TRON_TX_HASH)

        assert isinstance(info, TransactionInfo)
        assert info.tx_hash == TRON_TX_HASH
        assert info.chain == ChainId.TRON
        assert info.success is True
        assert info.sender == "TRonSenderAddress11111111111111111111111"
        assert info.recipient == "TRonRecipientAddr2222222222222222222222"
        assert info.amount.amount == 1_000_000
        assert info.amount.symbol == "TRX"

    @pytest.mark.asyncio
    async def test_failed_transaction(self):
        client = self._make_client()
        client._client.get_transaction.return_value = TRON_TX_FAILED

        info = await client.get_transaction(TRON_TX_HASH)

        assert info.success is False
        assert info.amount.amount == 500_000

    @pytest.mark.asyncio
    async def test_transaction_not_found_raises_rpc_error(self):
        client = self._make_client()
        client._client.get_transaction.side_effect = Exception("Transaction not found")

        with pytest.raises(RPCError):
            await client.get_transaction("nonexistent_hash")

    @pytest.mark.asyncio
    async def test_rpc_call_uses_correct_tx_hash(self):
        client = self._make_client()
        client._client.get_transaction.return_value = TRON_TX_SUCCESS

        await client.get_transaction(TRON_TX_HASH)

        client._client.get_transaction.assert_called_once_with(TRON_TX_HASH)


# ---------------------------------------------------------------------------
# Sui get_transaction tests
# ---------------------------------------------------------------------------

SUI_TX_HASH = "EzJydDxNhyBiCXd2oBgkQCPEkQdnz1234567890abcdef1234567890abcdef12"

SUI_RPC_RESPONSE_SUCCESS = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": {
        "digest": SUI_TX_HASH,
        "transaction": {
            "data": {
                "sender": "0xSuiSender111111111111111111111111111111111111111111111111111111",
            }
        },
        "effects": {
            "status": {"status": "success"},
            "executedEpoch": "100",
        },
        "balanceChanges": [
            {
                "owner": {"AddressOwner": "0xSuiSender111111111111111111111111111111111111111111111111111111"},
                "coinType": "0x2::sui::SUI",
                "amount": "-1000000000",
            },
            {
                "owner": {"AddressOwner": "0xSuiRecipient2222222222222222222222222222222222222222222222222222"},
                "coinType": "0x2::sui::SUI",
                "amount": "1000000000",
            },
        ],
    },
}

SUI_RPC_RESPONSE_FAILED = {
    "jsonrpc": "2.0",
    "id": 1,
    "result": {
        "digest": SUI_TX_HASH,
        "transaction": {
            "data": {
                "sender": "0xSuiSender111111111111111111111111111111111111111111111111111111",
            }
        },
        "effects": {
            "status": {"status": "failure", "error": "InsufficientGas"},
            "executedEpoch": "100",
        },
        "balanceChanges": [],
    },
}

SUI_RPC_RESPONSE_NOT_FOUND = {
    "jsonrpc": "2.0",
    "id": 1,
    "error": {"code": -32602, "message": "Transaction not found"},
}


class TestSuiGetTransaction:
    """Tests for SuiChainClient.get_transaction()."""

    def _make_client(self):
        from blockclaw.chains.sui.client import SuiChainClient
        from blockclaw.rpc.manager import RPCManager

        rpc = MagicMock(spec=RPCManager)
        rpc.get_url.return_value = "https://fullnode.devnet.sui.io"
        return SuiChainClient(rpc_manager=rpc)

    @pytest.mark.asyncio
    async def test_successful_transaction(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", return_value=SUI_RPC_RESPONSE_SUCCESS):
            info = await client.get_transaction(SUI_TX_HASH)

        assert isinstance(info, TransactionInfo)
        assert info.tx_hash == SUI_TX_HASH
        assert info.chain == ChainId.SUI
        assert info.success is True
        assert info.sender == "0xSuiSender111111111111111111111111111111111111111111111111111111"
        assert info.recipient == "0xSuiRecipient2222222222222222222222222222222222222222222222222222"
        assert info.amount.amount == 1_000_000_000
        assert info.amount.symbol == "SUI"

    @pytest.mark.asyncio
    async def test_failed_transaction(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", return_value=SUI_RPC_RESPONSE_FAILED):
            info = await client.get_transaction(SUI_TX_HASH)

        assert info.success is False
        assert info.chain == ChainId.SUI

    @pytest.mark.asyncio
    async def test_transaction_not_found_raises_rpc_error(self):
        client = self._make_client()
        with patch.object(client, "_rpc_request", side_effect=RPCError("Transaction not found")):
            with pytest.raises(RPCError):
                await client.get_transaction("nonexistent_hash")

    @pytest.mark.asyncio
    async def test_rpc_request_uses_correct_method_and_params(self):
        client = self._make_client()
        with patch.object(
            client, "_rpc_request", return_value=SUI_RPC_RESPONSE_SUCCESS
        ) as mock_rpc:
            await client.get_transaction(SUI_TX_HASH)

        mock_rpc.assert_called_once_with(
            "sui_getTransactionBlock",
            [SUI_TX_HASH, {"showInput": True, "showEffects": True, "showBalanceChanges": True}],
        )
