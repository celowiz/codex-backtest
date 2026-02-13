import { ArrowDownToLine } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatDate, formatPercent } from "@/lib/format";
import type { Trade } from "@/types/backtest";

interface TradesTableCardProps {
  trades: Trade[];
  isLoading: boolean;
}

function getTradeReturn(trade: Trade) {
  return trade.net_return ?? trade.return ?? trade.gross_return ?? 0;
}

function getPositionBadgeClass(positionType: string) {
  const normalized = positionType.trim().toLowerCase();

  if (normalized === "long") {
    return "border-emerald-500/40 bg-emerald-500/15 text-emerald-400";
  }

  if (normalized === "short") {
    return "border-red-500/40 bg-red-500/15 text-red-400";
  }

  return "border-border text-foreground";
}

export function TradesTableCard({ trades, isLoading }: TradesTableCardProps) {
  return (
    <Card className="panel-hover">
      <CardHeader>
        <div className="flex items-center gap-2">
          <ArrowDownToLine className="h-4 w-4 text-primary" />
          <CardTitle>Trades</CardTitle>
        </div>
        <CardDescription>Executed trades with timing and return profile.</CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 6 }).map((_, index) => (
              <Skeleton key={index} className="h-10 w-full" />
            ))}
          </div>
        ) : trades.length === 0 ? (
          <div className="rounded-md border border-dashed border-border px-4 py-10 text-center text-sm text-muted-foreground">
            No trade log returned by the backend for this run.
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Entry Date</TableHead>
                <TableHead>Exit Date</TableHead>
                <TableHead>Return</TableHead>
                <TableHead>Duration</TableHead>
                <TableHead>Position</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {trades.map((trade, index) => {
                const tradeReturn = getTradeReturn(trade);
                return (
                  <TableRow key={`${trade.entry_date}-${trade.exit_date}-${index}`}>
                    <TableCell>{formatDate(trade.entry_date)}</TableCell>
                    <TableCell>{formatDate(trade.exit_date)}</TableCell>
                    <TableCell className={tradeReturn >= 0 ? "text-emerald-500" : "text-red-400"}>
                      {formatPercent(tradeReturn)}
                    </TableCell>
                    <TableCell>{trade.duration} bars</TableCell>
                    <TableCell>
                      <Badge variant="outline" className={getPositionBadgeClass(trade.position_type)}>
                        {trade.position_type}
                      </Badge>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
