import { useEffect, useMemo, useState } from 'react';
import { Text, View } from 'react-native';

import { MandacorApiClient } from '@/src/api/client';
import { ActionButton, Card, SectionHeader, TechnicalRow, uiStyles } from '@/src/components/ui';
import { useMandacor } from '@/src/state/AppContext';
import { PaintAvailability, StockShop } from '@/src/types/api';

const shops: { id: StockShop; label: string }[] = [
  { id: 'ARARIPINA', label: 'ARARIPINA' },
  { id: 'SIMOES', label: 'SIMÕES' },
];
const labels: Record<PaintAvailability['status'], string> = {
  ready_in_stock: 'TINTA PRONTA EM ESTOQUE',
  made_to_order: 'PREPARAR (MANIP)',
  ready_out_of_stock: 'TINTA PRONTA SEM ESTOQUE',
  review: 'ESTOQUE REQUER CONFERÊNCIA',
  not_found: 'CADASTRO NÃO ENCONTRADO',
  unavailable: 'GESTÃOCLICK INDISPONÍVEL',
  unconfigured: 'CONEXÃO NÃO CONFIGURADA',
};
const productLabel = {
  in_stock: 'Pronta — em estoque',
  out_of_stock: 'Pronta — sem estoque',
  made_to_order: 'Manipulada — preparar',
  review: 'Conferir disponibilidade',
  inactive: 'Cadastro inativo',
};

export function StockShopSelector() {
  const { stockShop, selectStockShop } = useMandacor();
  const [error, setError] = useState(false);
  return <View style={{ gap: 8 }}>
    <Text style={uiStyles.muted}>Loja da consulta: {shops.find((s) => s.id === stockShop)?.label ?? 'selecione uma vez'}</Text>
    {shops.map((shop) => <ActionButton key={shop.id} label={(stockShop === shop.id ? '✓ ' : '') + shop.label}
      secondary={stockShop !== shop.id} disabled={stockShop === shop.id}
      onPress={() => { setError(false); void selectStockShop(shop.id).catch(() => setError(true)); }} />)}
    {error && <Text style={uiStyles.muted}>Não foi possível salvar a loja. Tente novamente.</Text>}
  </View>;
}

export function FormulaStockCard({ code, refreshKey }: { code: string; refreshKey?: number }) {
  const { baseUrl, stockShop } = useMandacor();
  const client = useMemo(() => new MandacorApiClient(baseUrl), [baseUrl]);
  const [result, setResult] = useState<PaintAvailability | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let current = true;
    setResult(null);
    setFailed(false);
    if (!stockShop || !code) { setLoading(false); return; }
    setLoading(true);
    void client.formulaAvailability(code, stockShop)
      .then((value) => { if (current) setResult(value); })
      .catch(() => { if (current) setFailed(true); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [client, code, stockShop, retry, refreshKey]);

  // Never show availability from a previous formula or another store.
  const visible = stockShop && result?.shop_id === stockShop ? result : null;
  return <Card tone={visible?.status === 'ready_in_stock' ? 'success' : 'info'}>
    <SectionHeader>GESTÃOCLICK · CONSULTA AUTOMÁTICA</SectionHeader>
    {!stockShop ? <StockShopSelector /> : <Text style={uiStyles.muted}>Loja: {shops.find((s) => s.id === stockShop)?.label} · Alterável em Configurações</Text>}
    {loading && <Text style={uiStyles.muted}>Conferindo estoque da fórmula candidata…</Text>}
    {failed && <Text style={uiStyles.muted}>Não foi possível consultar o estoque. A disponibilidade não está confirmada.</Text>}
    {visible && <>
      <SectionHeader>{labels[visible.status]}</SectionHeader>
      <TechnicalRow label="Código SkyMix" value={visible.formula_code} />
      {!!visible.universal_code && <TechnicalRow label="Universal" value={visible.universal_code} />}
      <Text style={uiStyles.muted}>{visible.message}</Text>
      {visible.products.filter((p) => p.status !== 'inactive').map((p, index) => <View key={p.code + ':' + index} style={{ gap: 4 }}>
        <Text style={uiStyles.muted}>{p.name}</Text>
        <TechnicalRow label="Código GestãoClick" value={p.code} />
        <TechnicalRow label="Tipo" value={productLabel[p.status]} />
        {p.stock !== null && <TechnicalRow label="Estoque informado" value={p.stock.toLocaleString('pt-BR')} />}
      </View>)}
      {visible.complete && <Text style={uiStyles.muted}>Consulta: {new Date(visible.checked_at).toLocaleString('pt-BR')}</Text>}
      <Text style={uiStyles.muted}>Estoque e coincidência de cadastro não comprovam que a cor do veículo está exata. Confira a chapinha.</Text>
    </>}
    {!!stockShop && !loading && <ActionButton label="ATUALIZAR ESTOQUE"} secondary onPress={() => setRetry((v) => v + 1)} />}
  </Card>;
}
