/** 组织与区域管理：树形主体与区域归属维护。 */

import { useMemo, useState } from "react";
import {
  App as AntApp,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
} from "antd";
import type { TableProps } from "antd";

import { assetMasterApi, type Organization, type Region } from "../api/assetMaster";
import { errorMessage } from "../api/client";
import { useQuery } from "../api/useQuery";

const ORG_TYPES = [
  { value: "GOV", label: "政府机构" },
  { value: "COMPANY", label: "企业" },
  { value: "DEPARTMENT", label: "部门" },
];

const STATUS_OPTIONS = [
  { value: "ACTIVE", label: "启用" },
  { value: "DISABLED", label: "停用" },
];

export default function OrgsPage() {
  const { message } = AntApp.useApp();
  const [tab, setTab] = useState("organizations");
  const [orgPage, setOrgPage] = useState(1);
  const [regionPage, setRegionPage] = useState(1);
  const [orgKeyword, setOrgKeyword] = useState("");
  const [regionKeyword, setRegionKeyword] = useState("");
  const [orgModalOpen, setOrgModalOpen] = useState(false);
  const [regionModalOpen, setRegionModalOpen] = useState(false);
  const [editingOrg, setEditingOrg] = useState<Organization | null>(null);
  const [editingRegion, setEditingRegion] = useState<Region | null>(null);
  const [orgForm] = Form.useForm();
  const [regionForm] = Form.useForm();

  const orgs = useQuery(
    () => assetMasterApi.listOrganizations({ page: orgPage, page_size: 10, keyword: orgKeyword }),
    [orgPage, orgKeyword],
  );
  const regions = useQuery(
    () =>
      assetMasterApi.listRegions({ page: regionPage, page_size: 10, keyword: regionKeyword }),
    [regionPage, regionKeyword],
  );
  const options = useQuery(() => assetMasterApi.orgOptions(), []);

  const orgColumns = useMemo<TableProps<Organization>["columns"]>(
    () => [
      { title: "编码", dataIndex: "code", width: 160 },
      { title: "名称", dataIndex: "name" },
      {
        title: "类型",
        dataIndex: "org_type",
        width: 120,
        render: (value: string) => ORG_TYPES.find((item) => item.value === value)?.label ?? value,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 100,
        render: (value: string) => (
          <Tag color={value === "ACTIVE" ? "green" : "default"}>
            {value === "ACTIVE" ? "启用" : "停用"}
          </Tag>
        ),
      },
      { title: "说明", dataIndex: "description", ellipsis: true },
      {
        title: "操作",
        width: 100,
        render: (_, record) => (
          <Button
            type="link"
            size="small"
            onClick={() => {
              setEditingOrg(record);
              orgForm.setFieldsValue(record);
              setOrgModalOpen(true);
            }}
          >
            编辑
          </Button>
        ),
      },
    ],
    [orgForm],
  );

  const regionColumns = useMemo<TableProps<Region>["columns"]>(
    () => [
      { title: "编码", dataIndex: "code", width: 160 },
      { title: "名称", dataIndex: "name" },
      { title: "层级", dataIndex: "level", width: 80 },
      { title: "所属组织", dataIndex: "organization_name", width: 200 },
      {
        title: "状态",
        dataIndex: "status",
        width: 100,
        render: (value: string) => (
          <Tag color={value === "ACTIVE" ? "green" : "default"}>
            {value === "ACTIVE" ? "启用" : "停用"}
          </Tag>
        ),
      },
      {
        title: "操作",
        width: 100,
        render: (_, record) => (
          <Button
            type="link"
            size="small"
            onClick={() => {
              setEditingRegion(record);
              regionForm.setFieldsValue(record);
              setRegionModalOpen(true);
            }}
          >
            编辑
          </Button>
        ),
      },
    ],
    [regionForm],
  );

  async function submitOrganization() {
    try {
      const values = await orgForm.validateFields();
      if (editingOrg) {
        await assetMasterApi.updateOrganization(editingOrg.id, values);
        message.success("组织已更新");
      } else {
        await assetMasterApi.createOrganization(values);
        message.success("组织已创建");
      }
      setOrgModalOpen(false);
      orgs.reload();
      options.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  async function submitRegion() {
    try {
      const values = await regionForm.validateFields();
      if (editingRegion) {
        await assetMasterApi.updateRegion(editingRegion.id, values);
        message.success("区域已更新");
      } else {
        await assetMasterApi.createRegion(values);
        message.success("区域已创建");
      }
      setRegionModalOpen(false);
      regions.reload();
      options.reload();
    } catch (error) {
      if (error instanceof Error) {
        message.error(errorMessage(error));
      }
    }
  }

  return (
    <Card
      title="组织与区域"
      extra={
        <Button
          type="primary"
          onClick={() => {
            if (tab === "organizations") {
              setEditingOrg(null);
              orgForm.resetFields();
              orgForm.setFieldsValue({ org_type: "GOV", status: "ACTIVE" });
              setOrgModalOpen(true);
            } else {
              setEditingRegion(null);
              regionForm.resetFields();
              regionForm.setFieldsValue({ level: 3, status: "ACTIVE" });
              setRegionModalOpen(true);
            }
          }}
        >
          新建{tab === "organizations" ? "组织" : "区域"}
        </Button>
      }
    >
      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "organizations",
            label: "组织",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Input.Search
                  allowClear
                  placeholder="按编码或名称搜索组织"
                  style={{ maxWidth: 320 }}
                  onSearch={(value) => {
                    setOrgPage(1);
                    setOrgKeyword(value);
                  }}
                />
                <Table
                  rowKey="id"
                  size="small"
                  loading={orgs.loading}
                  columns={orgColumns}
                  dataSource={orgs.data?.items ?? []}
                  pagination={{
                    current: orgPage,
                    pageSize: 10,
                    total: orgs.data?.total ?? 0,
                    onChange: setOrgPage,
                  }}
                />
              </Space>
            ),
          },
          {
            key: "regions",
            label: "区域",
            children: (
              <Space direction="vertical" style={{ width: "100%" }} size="middle">
                <Input.Search
                  allowClear
                  placeholder="按编码或名称搜索区域"
                  style={{ maxWidth: 320 }}
                  onSearch={(value) => {
                    setRegionPage(1);
                    setRegionKeyword(value);
                  }}
                />
                <Table
                  rowKey="id"
                  size="small"
                  loading={regions.loading}
                  columns={regionColumns}
                  dataSource={regions.data?.items ?? []}
                  pagination={{
                    current: regionPage,
                    pageSize: 10,
                    total: regions.data?.total ?? 0,
                    onChange: setRegionPage,
                  }}
                />
              </Space>
            ),
          },
        ]}
      />

      <Modal
        title={editingOrg ? "编辑组织" : "新建组织"}
        open={orgModalOpen}
        onCancel={() => setOrgModalOpen(false)}
        onOk={submitOrganization}
        destroyOnHidden
      >
        <Form form={orgForm} layout="vertical">
          {!editingOrg && (
            <Form.Item
              name="code"
              label="组织编码"
              rules={[{ required: true, message: "请输入组织编码" }]}
            >
              <Input placeholder="例如 TJ-TRAFFIC" />
            </Form.Item>
          )}
          <Form.Item name="name" label="组织名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="org_type" label="组织类型">
            <Select options={ORG_TYPES} />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item name="parent_id" label="上级组织">
            <Select
              allowClear
              placeholder="不选择表示顶级组织"
              options={(options.data?.organizations ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={editingRegion ? "编辑区域" : "新建区域"}
        open={regionModalOpen}
        onCancel={() => setRegionModalOpen(false)}
        onOk={submitRegion}
        destroyOnHidden
      >
        <Form form={regionForm} layout="vertical">
          {!editingRegion && (
            <Form.Item
              name="code"
              label="区域编码"
              rules={[{ required: true, message: "请输入区域编码" }]}
            >
              <Input placeholder="例如 TJ-HP" />
            </Form.Item>
          )}
          <Form.Item name="name" label="区域名称" rules={[{ required: true, message: "请输入名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item name="level" label="行政层级">
            <InputNumber min={1} max={5} style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item name="organization_id" label="所属组织">
            <Select
              allowClear
              options={(options.data?.organizations ?? []).map((item) => ({
                value: item.id,
                label: `${item.code} ${item.name}`,
              }))}
            />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={2} maxLength={500} />
          </Form.Item>
        </Form>
      </Modal>
    </Card>
  );
}
