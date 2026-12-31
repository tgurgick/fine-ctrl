import React, { useState, useEffect } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, Card, Table, Modal, TextArea, LoadingSpinner, useToast } from '../components';
import { apiClient, getErrorDetail } from '../api/client';

interface DataExample {
  id: string;
  input: string;
  output: string;
  created_at: string;
}

interface NewExample {
  input: string;
  output: string;
}

interface Dataset {
  id: string;
  version: number;
}

interface DatasetDetail extends Dataset {
  examples: DataExample[];
}

export const DataEditorPage: React.FC = () => {
  const { taskId } = useParams<{ taskId: string }>();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [examples, setExamples] = useState<DataExample[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [newInput, setNewInput] = useState('');
  const [newOutput, setNewOutput] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const { showToast } = useToast();

  useEffect(() => {
    fetchExamples();
  }, [taskId]);

  const fetchExamples = async () => {
    try {
      // Datasets are returned newest first; the editor works on the latest one.
      const datasets = await apiClient.get<Dataset[]>(`/api/v1/datasets/task/${taskId}`);
      const latest = Array.isArray(datasets) && datasets.length > 0 ? datasets[0] : null;
      setDataset(latest);

      if (latest) {
        const detail = await apiClient.get<DatasetDetail>(`/api/v1/datasets/${latest.id}`);
        setExamples(detail.examples ?? []);
      } else {
        setExamples([]);
      }
    } catch {
      showToast('Failed to load examples', 'error');
      setExamples([]);
    } finally {
      setIsLoading(false);
    }
  };

  const saveExamples = async (newExamples: NewExample[]) => {
    if (dataset) {
      await apiClient.post(`/api/v1/datasets/${dataset.id}/examples`, newExamples);
    } else {
      await apiClient.post('/api/v1/datasets/', { task_id: taskId, examples: newExamples });
    }
  };

  const handleAddExample = async () => {
    setIsSubmitting(true);
    try {
      await saveExamples([{ input: newInput, output: newOutput }]);

      showToast('Example added successfully!', 'success');
      setIsModalOpen(false);
      setNewInput('');
      setNewOutput('');
      fetchExamples();
    } catch (error) {
      showToast(getErrorDetail(error, 'Failed to add example'), 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleGenerateExamples = async () => {
    setIsGenerating(true);
    try {
      showToast('Generating examples...', 'info');
      const generated = await apiClient.post<NewExample[]>(
        `/api/v1/datasets/task/${taskId}/generate?count=10`
      );
      if (!generated.length) {
        showToast('No examples were generated', 'error');
        return;
      }
      await saveExamples(generated);
      showToast(`Generated ${generated.length} examples!`, 'success');
      fetchExamples();
    } catch (error) {
      showToast(getErrorDetail(error, 'Failed to generate examples'), 'error');
    } finally {
      setIsGenerating(false);
    }
  };

  const columns = [
    { key: 'input', header: 'Input' },
    { key: 'output', header: 'Output' },
    {
      key: 'created_at',
      header: 'Created',
      render: (row: DataExample) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  if (isLoading) {
    return <LoadingSpinner className="min-h-screen" />;
  }

  return (
    <div className="container mx-auto px-4 py-8">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Training Data</h1>
          <p className="text-gray-600 mt-2">
            {examples.length} examples{dataset ? ` · dataset v${dataset.version}` : ''}
          </p>
        </div>
        <div className="flex gap-3">
          <Button
            variant="secondary"
            onClick={handleGenerateExamples}
            isLoading={isGenerating}
            disabled={isSubmitting}
          >
            Generate Examples
          </Button>
          <Button onClick={() => setIsModalOpen(true)} disabled={isGenerating}>
            Add Example
          </Button>
          {dataset && (
            <Link to={`/tasks/${taskId}/training`}>
              <Button variant="secondary">Go to Training</Button>
            </Link>
          )}
        </div>
      </div>

      <Card>
        <Table data={examples} columns={columns} />
      </Card>

      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        title="Add Training Example"
        footer={
          <>
            <Button variant="ghost" onClick={() => setIsModalOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleAddExample}
              isLoading={isSubmitting}
              disabled={isGenerating || !newInput.trim() || !newOutput.trim()}
            >
              Add Example
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <TextArea
            label="Input"
            value={newInput}
            onChange={(e) => setNewInput(e.target.value)}
            placeholder="Enter the input text..."
            rows={4}
          />
          <TextArea
            label="Output"
            value={newOutput}
            onChange={(e) => setNewOutput(e.target.value)}
            placeholder="Enter the expected output..."
            rows={4}
          />
        </div>
      </Modal>
    </div>
  );
};
