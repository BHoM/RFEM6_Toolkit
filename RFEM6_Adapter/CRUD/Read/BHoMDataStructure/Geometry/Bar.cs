/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;

using BH.Engine.Base;
using BH.Engine.Geometry;
using BH.oM.Adapter;
using BH.oM.Geometry;
using BH.oM.Structure.Elements;
using BH.oM.Structure.SectionProperties;
using BH.oM.Structure.Constraints;

using BH.oM.Adapters.RFEM6;
using BH.oM.Adapters.RFEM6.Fragments;
using BH.oM.Adapters.RFEM6.IntermediateDatastructure.Geometry;
using StructureCore = Dlubal.Api.Rfem.StructureCore;

namespace BH.Adapter.RFEM6
{
    public partial class RFEM6Adapter
    {

        private List<Bar> ReadBars(List<string> ids = null)
        {

            List<Bar> barList = new List<Bar>();

            List<StructureCore.Member> allRfMembers = GetObjectList(new StructureCore.Member());

            Dictionary<int, Node> nodes = this.GetCachedOrReadAsDictionary<int, Node>();
            Dictionary<int, ISectionProperty> sections = this.GetCachedOrReadAsDictionary<int, ISectionProperty>();
            Dictionary<int, Constraint6DOF> hinges = ReadMemberHinges().ToDictionary(h => h.GetRFEM6ID(), h => h.Constraint);
            Dictionary<int, StructureCore.Line> lines = GetObjectList(new StructureCore.Line())
                .Where(line => line.No > 0)
                .GroupBy(line => line.No)
                .ToDictionary(group => group.Key, group => group.First());
            int rigidCount = 0;

            foreach (var rfMember in allRfMembers)
            {

               
                Node node0 = null;
                nodes.TryGetValue(rfMember.NodeStart, out node0);

                Node node1 = null;
                nodes.TryGetValue(rfMember.NodeEnd, out node1);

                ISectionProperty section = null;
                sections.TryGetValue(rfMember.CrossSectionEnd, out section);

                lines.TryGetValue(rfMember.Line, out StructureCore.Line line);
                Bar bhBar = rfMember.FromRFEM(node0, node1, section, nodes, line);
                if (bhBar.FindFragment<RFEMMemberData>()?.MemberType == "Rigid")
                    rigidCount++;

                bhBar.Release = new BarRelease
                {
                    Name = rfMember.MemberHingeStart > 0 || rfMember.MemberHingeEnd > 0 ? null : "FixFix",
                    StartRelease = HingeOrFixed(hinges, rfMember.MemberHingeStart),
                    EndRelease = HingeOrFixed(hinges, rfMember.MemberHingeEnd),
                };

                barList.Add(bhBar);

            }

            AttachSupportedNodesLyingOnBars(barList, nodes);

            if (rigidCount > 0)
                BH.Engine.Base.Compute.RecordWarning($"{rigidCount} RFEM rigid member(s) have no BHoM bar type and no cross-section. They were read as flexural bars, with the rigid type kept on the bar so they can be pushed back.");

            return barList;
        }

        // A supported node that sits on a member, but is not an end, a line vertex or a nodes-on-member entry, never reaches the bar.
        private static void AttachSupportedNodesLyingOnBars(List<Bar> bars, Dictionary<int, Node> nodes)
        {
            HashSet<int> barEnds = new HashSet<int>();
            foreach (Bar bar in bars)
            {
                if (bar.Start != null)
                    barEnds.Add(bar.Start.GetRFEM6ID());
                if (bar.End != null)
                    barEnds.Add(bar.End.GetRFEM6ID());
            }

            foreach (Node node in nodes.Values)
            {
                if (node?.Support == null || node.Position == null)
                    continue;

                int nodeId = node.GetRFEM6ID();
                if (nodeId <= 0 || barEnds.Contains(nodeId))
                    continue;

                foreach (Bar bar in bars)
                {
                    if (!LiesBetweenEnds(bar, node.Position))
                        continue;

                    RFEMLine memberLine = bar.FindFragment<RFEMLine>();
                    if (memberLine?.Nodes != null && memberLine.Nodes.Any(existing => existing != null && existing.GetRFEM6ID() == nodeId))
                        continue;

                    RFEMMemberData memberData = bar.FindFragment<RFEMMemberData>();
                    if (memberData == null)
                    {
                        memberData = new RFEMMemberData();
                        bar.Fragments.Add(memberData);
                    }

                    if (memberData.NodesOnMember == null)
                        memberData.NodesOnMember = new List<Node>();
                    if (memberData.NodesOnMember.Any(existing => existing != null && existing.GetRFEM6ID() == nodeId))
                        continue;

                    memberData.NodesOnMember.Add(node);
                }
            }
        }

        private static bool LiesBetweenEnds(Bar bar, Point point)
        {
            if (bar.Start?.Position == null || bar.End?.Position == null)
                return false;

            Vector axis = bar.End.Position - bar.Start.Position;
            double lengthSquared = axis.SquareLength();
            double tolerance = BH.oM.Geometry.Tolerance.Distance;
            if (lengthSquared <= tolerance * tolerance)
                return false;

            Vector toPoint = point - bar.Start.Position;
            double along = toPoint.DotProduct(axis) / lengthSquared;
            if (along <= 0 || along >= 1)
                return false;

            Vector offset = toPoint - axis * along;
            return offset.SquareLength() <= tolerance * tolerance;
        }

        private static Constraint6DOF HingeOrFixed(Dictionary<int, Constraint6DOF> hinges, int hingeNo)
        {
            return hingeNo > 0 && hinges.TryGetValue(hingeNo, out Constraint6DOF hinge) ? hinge : BH.Engine.Structure.Create.FixConstraint6DOF();
        }

    }
}




