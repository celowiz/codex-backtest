import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { downloadBacktestReport, getApiErrorMessage } from "@/lib/api";

interface DownloadTearsheetButtonProps {
  backtestId: number | null;
}

export function DownloadTearsheetButton({ backtestId }: DownloadTearsheetButtonProps) {
  const downloadMutation = useMutation({
    mutationFn: downloadBacktestReport,
    onSuccess: (blob, id) => {
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `backtest_${id}_tearsheet.html`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    },
  });

  return (
    <div className="space-y-3">
      <Button
        variant="secondary"
        disabled={!backtestId || downloadMutation.isPending}
        onClick={() => {
          if (!backtestId) {
            return;
          }
          downloadMutation.mutate(backtestId);
        }}
      >
        <Download className="h-4 w-4" />
        {downloadMutation.isPending ? "Generating Tear Sheet..." : "Download Tear Sheet"}
      </Button>

      {downloadMutation.isError ? <Alert>{getApiErrorMessage(downloadMutation.error)}</Alert> : null}
    </div>
  );
}
